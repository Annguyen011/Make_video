"""ComfyUI-backed text-to-image provider for one verified workflow profile."""

from __future__ import annotations

import random
import time
from pathlib import Path
from datetime import datetime, timezone

from PIL import Image

from ...domain.errors import ErrorCode, StudioError, err
from ...domain.models import (
    AssetKind,
    DataLocation,
    Pricing,
    ProviderHealth,
    VisualMode,
)
from ...domain.providers import ProviderCapabilities
from .base import ImageRequest, ImageResult
from .comfyui import ComfyUIClient
from .workflow_registry import WorkflowInstance


class ComfyUIImageProvider:
    def __init__(self, client: ComfyUIClient, instance: WorkflowInstance) -> None:
        self.client = client
        self.instance = instance
        self.provider_id = instance.profile.profile_id
        self._upload_cache: dict[str, str] = {}
        self._health_cache: tuple[float, ProviderHealth] | None = None
        self._health_ttl_s = 10.0

    def health(self) -> ProviderHealth:
        profile = self.instance.profile
        if profile.template_only or not profile.enabled:
            return ProviderHealth.DISABLED
        now = datetime.now(timezone.utc).timestamp()
        if self._health_cache and now - self._health_cache[0] < self._health_ttl_s:
            return self._health_cache[1]
        try:
            self.client.system_stats()
            status = ProviderHealth.READY
        except StudioError:
            status = ProviderHealth.UNREACHABLE
        self._health_cache = (now, status)
        return status

    def capabilities(self) -> ProviderCapabilities:
        profile = self.instance.profile
        presets = profile.native_presets
        return ProviderCapabilities(
            provider_id=self.provider_id,
            modes=[VisualMode.T2I],
            supported_resolutions=sorted({(p.width, p.height) for p in presets}),
            model_revision=profile.model_revision,
            output_kinds=[AssetKind.IMAGE],
            data_location=DataLocation.LOCAL,
            pricing=Pricing.LOCAL_NO_API_FEE,
            health=self.health(),
            docs_url="https://docs.comfy.org/development/comfyui-server/comms_routes",
            license_reference=profile.license_reference,
        )

    def generate(self, request: ImageRequest, *, work_dir: Path) -> ImageResult:
        self.instance.validate_production()
        if self.instance.profile.mode != VisualMode.T2I:
            raise err(ErrorCode.UNSUPPORTED_MODE, "Profile không phải T2I.")
        if not request.prompt.strip():
            raise err(ErrorCode.INVALID_PROMPT, "Prompt rỗng.")
        preset = self.instance.preset_for(
            width=request.width or None, height=request.height or None, duration_ms=None
        )
        seed = request.seed
        if seed is None and self.instance.supports("seed"):
            seed = random.SystemRandom().randint(0, 2**32 - 1)
        values = {
            "positive_prompt": request.prompt,
            "negative_prompt": request.negative_prompt,
            "seed": seed,
            "width": preset.width,
            "height": preset.height,
        }
        graph = self.instance.bind(values)
        work_dir.mkdir(parents=True, exist_ok=True)
        prompt_id = self.client.submit_prompt(graph)
        descriptor = self._wait(prompt_id)
        target = work_dir / f"image_{descriptor['filename']}"
        self.client.download_view(
            str(descriptor["filename"]),
            subfolder=str(descriptor.get("subfolder", "")),
            type_=str(descriptor.get("type", "output")),
            target=target,
        )
        try:
            with Image.open(target) as img:
                img.verify()
            with Image.open(target) as img:
                width, height = img.size
        except Exception as exc:  # noqa: BLE001 - corrupt provider output
            target.unlink(missing_ok=True)
            raise err(ErrorCode.MEDIA_INVALID, f"Output ảnh không hợp lệ: {exc}") from exc
        return ImageResult(
            path=target,
            width=width,
            height=height,
            metadata={
                "prompt_id": prompt_id,
                "seed": seed,
                "preset": preset.name,
                "graph_sha256": self.instance.actual_graph_hash(),
                "provider_id": self.provider_id,
            },
        )

    def _wait(self, prompt_id: str, *, timeout: float = 900.0) -> dict:
        deadline = time.monotonic() + timeout
        delay = 1.0
        while time.monotonic() < deadline:
            history = self.client.history(prompt_id)
            if history:
                status = history.get("status") or {}
                if status.get("status_str") == "error":
                    raise err(ErrorCode.GENERATION_FAILED, "ComfyUI báo lỗi khi tạo ảnh.")
                outputs = history.get("outputs") or {}
                for node_out in outputs.values():
                    for item in node_out.get("images") or []:
                        if isinstance(item, dict) and item.get("filename"):
                            return item
                if outputs:
                    raise err(
                        ErrorCode.PROVIDER_OUTPUT_MISSING,
                        "Output node không trả ảnh như profile khai báo.",
                    )
            time.sleep(delay)
            delay = min(delay * 1.5, 5.0)
        raise err(
            ErrorCode.RATE_LIMIT,
            "Quá thời gian chờ tạo ảnh từ ComfyUI.",
            retryable=True,
        )
