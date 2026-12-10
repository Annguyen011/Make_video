"""ComfyUI-backed video provider for one verified workflow profile."""

from __future__ import annotations

import hashlib
import random
from datetime import datetime, timezone
from pathlib import Path

from ...domain.errors import ErrorCode, StudioError, err
from ...domain.models import (
    AssetKind,
    AssetRole,
    DataLocation,
    Pricing,
    ProviderHealth,
    required_roles,
)
from ...domain.providers import ProviderCapabilities
from .base import ProviderResult, ResolvedVideoRequest, Snapshot, Submission
from .comfyui import ComfyUIClient
from .workflow_registry import ROLE_BINDING_NAMES, WorkflowInstance


class ComfyUIVideoProvider:
    def __init__(self, client: ComfyUIClient, instance: WorkflowInstance) -> None:
        self.client = client
        self.instance = instance
        self.provider_id = instance.profile.profile_id
        self._upload_cache: dict[str, str] = {}
        self._health_cache: tuple[float, ProviderHealth] | None = None
        self._health_ttl_s = 10.0

    # -- metadata ------------------------------------------------------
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
        health = self.health()
        return ProviderCapabilities(
            provider_id=self.provider_id,
            modes=[profile.mode],
            input_roles=sorted(
                {ROLE_BINDING_NAMES[k] for k in profile.bindings if k in ROLE_BINDING_NAMES},
                key=lambda r: r.value,
            ),
            supported_video_durations_ms=sorted({p.duration_ms for p in presets}),
            supported_fps=sorted({p.fps for p in presets}),
            supported_resolutions=sorted({(p.width, p.height) for p in presets}),
            model_revision=profile.model_revision,
            output_kinds=[AssetKind.VIDEO] if profile.output_kind == "video" else [AssetKind.IMAGE],
            native_audio=False,
            data_location=DataLocation.LOCAL,
            pricing=Pricing.LOCAL_NO_API_FEE,
            health=health,
            docs_url="https://docs.comfy.org/development/comfyui-server/comms_routes",
            license_reference=profile.license_reference,
        )

    # -- validation ----------------------------------------------------
    def validate(self, request: ResolvedVideoRequest) -> None:
        self.instance.validate_production()
        profile = self.instance.profile
        if request.mode != profile.mode:
            raise err(
                ErrorCode.UNSUPPORTED_MODE,
                f"Profile {self.provider_id} chỉ hỗ trợ {profile.mode.value}, không phải {request.mode.value}.",
            )
        if not request.prompt.strip():
            raise err(ErrorCode.INVALID_PROMPT, "Prompt rỗng.")
        if len(request.prompt) > 8000:
            raise err(ErrorCode.INVALID_PROMPT, "Prompt vượt 8000 ký tự.")
        for role in required_roles(request.mode):
            if not request.asset_paths.get(role.value):
                raise err(
                    ErrorCode.INCOMPATIBLE_ROLE,
                    f"Mode {request.mode.value} cần asset {role.value}.",
                )
        supported_roles = {
            role.value
            for binding_name, role in ROLE_BINDING_NAMES.items()
            if self.instance.supports(binding_name)
        }
        for role, paths in request.asset_paths.items():
            if paths and role not in supported_roles:
                label = {
                    AssetRole.SUBJECT_IMAGE.value: "nhân vật",
                    AssetRole.REFERENCE_IMAGE.value: "bối cảnh",
                }.get(role, role)
                raise err(
                    ErrorCode.INCOMPATIBLE_ROLE,
                    f"Workflow {self.provider_id} không hỗ trợ ảnh {label}.",
                    "Chọn workflow có binding tương ứng hoặc xóa ảnh tham chiếu này.",
                )
            if len(paths) > 1:
                raise err(
                    ErrorCode.INCOMPATIBLE_ROLE,
                    f"Workflow {self.provider_id} chỉ nhận một tệp cho role {role}.",
                    "Chọn một ảnh cho mỗi role hoặc dùng workflow hỗ trợ nhiều ảnh.",
                )
        if request.negative_prompt and not self.instance.supports("negative_prompt"):
            raise err(
                ErrorCode.UNSUPPORTED_SETTING,
                "Profile không hỗ trợ negative prompt.",
                "Xóa negative prompt hoặc chọn profile khác.",
            )
        if request.seed is not None and not self.instance.supports("seed"):
            raise err(ErrorCode.UNSUPPORTED_SETTING, "Profile không hỗ trợ seed tùy chỉnh.")
        self.instance.preset_for(
            width=request.width or None,
            height=request.height or None,
            duration_ms=request.duration_ms,
        )
        for role, paths in request.asset_paths.items():
            for path in paths:
                if not Path(path).is_file():
                    raise err(ErrorCode.FILE_MISSING, f"Thiếu tệp đầu vào {role}: {Path(path).name}")

    # -- submission ----------------------------------------------------
    def _upload(self, path: Path) -> str:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in self._upload_cache:
            return self._upload_cache[digest]
        name = f"{digest[:16]}{path.suffix.lower() or '.png'}"
        result = self.client.upload_image(path, name=name)
        stored = result["name"]
        if result.get("subfolder"):
            stored = f"{result['subfolder']}/{stored}"
        self._upload_cache[digest] = stored
        return stored

    def submit(self, request: ResolvedVideoRequest, *, work_dir: Path) -> Submission:
        self.validate(request)
        preset = self.instance.preset_for(
            width=request.width or None,
            height=request.height or None,
            duration_ms=request.duration_ms,
        )
        seed = request.seed
        if seed is None and self.instance.supports("seed"):
            seed = random.SystemRandom().randint(0, 2**32 - 1)
        values: dict = {
            "positive_prompt": request.prompt,
            "negative_prompt": request.negative_prompt,
            "seed": seed,
            "width": preset.width,
            "height": preset.height,
            "fps": preset.fps,
            "frames": preset.frames
            or max(1, int(round(preset.duration_ms / 1000 * preset.fps))),
        }
        for key, role in ROLE_BINDING_NAMES.items():
            paths = request.asset_paths.get(role.value)
            if paths and self.instance.supports(key):
                suffix = Path(paths[0]).suffix.lower()
                if suffix in {".mp4", ".webm", ".mov", ".mkv"}:
                    raise err(
                        ErrorCode.INCOMPATIBLE_ROLE,
                        f"Profile binding '{key}' hiện chỉ nhận ảnh trong adapter này.",
                        "Dùng profile video-input đã xác minh hoặc chuyển qua Flow thủ công.",
                    )
                values[key] = self._upload(Path(paths[0]))
        graph = self.instance.bind(values)
        prompt_id = self.client.submit_prompt(graph)
        return Submission(
            external_id=prompt_id,
            accepted_at=datetime.now(timezone.utc),
            provider_id=self.provider_id,
            effective={
                "profile_id": self.provider_id,
                "engine_id": self.instance.profile.provider_id,
                "seed": seed,
                "preset": preset.name,
                "width": preset.width,
                "height": preset.height,
                "duration_ms": preset.duration_ms,
                "fps": preset.fps,
                "graph_sha256": self.instance.actual_graph_hash(),
            },
        )

    # -- status --------------------------------------------------------
    def status(self, external_id: str) -> Snapshot:
        history = self.client.history(external_id)
        if history:
            status = history.get("status") or {}
            if status.get("status_str") == "error":
                messages = status.get("messages") or []
                detail = ""
                for item in messages:
                    if isinstance(item, list) and len(item) > 1 and isinstance(item[1], dict):
                        detail = str(item[1].get("exception_message", ""))[:300]
                return Snapshot(state="failed", stage="error", message=detail or "ComfyUI báo lỗi")
            outputs = history.get("outputs") or {}
            if outputs:
                return Snapshot(state="completed", stage="done", progress=None, outputs=outputs)
        queue = self.client.queue()
        running = [item[1] for item in queue.get("queue_running", []) if len(item) > 1]
        pending = [item[1] for item in queue.get("queue_pending", []) if len(item) > 1]
        if external_id in running:
            return Snapshot(state="running", stage="generating")
        if external_id in pending:
            return Snapshot(state="queued", stage="pending")
        return Snapshot(state="unknown", stage="not_in_queue", message="Không thấy prompt trong queue/history")

    # -- result --------------------------------------------------------
    def fetch_result(self, external_id: str, target_dir: Path) -> ProviderResult:
        history = self.client.history(external_id)
        outputs = history.get("outputs") or {}
        if not outputs:
            raise err(ErrorCode.PROVIDER_OUTPUT_MISSING, "ComfyUI history không có output.")
        profiles = self.instance.profile
        target_dir.mkdir(parents=True, exist_ok=True)
        files: list[Path] = []
        descriptors: list[dict] = []
        for node_id in profiles.output_node_ids:
            node_out = outputs.get(str(node_id)) or {}
            for key in ("gifs", "videos", "images", "audio"):
                for item in node_out.get(key) or []:
                    if not isinstance(item, dict) or "filename" not in item:
                        continue
                    descriptors.append(item)
                    filename = str(item["filename"])
                    target = target_dir / f"{len(files):03d}_{Path(filename).name}"
                    self.client.download_view(
                        filename,
                        subfolder=str(item.get("subfolder", "")),
                        type_=str(item.get("type", "output")),
                        target=target,
                    )
                    files.append(target)
        if not files:
            raise err(
                ErrorCode.PROVIDER_OUTPUT_MISSING,
                "Không tìm thấy output media ở các output node đã cấu hình.",
            )
        return ProviderResult(
            files=files,
            metadata={
                "prompt_id": external_id,
                "output_descriptors": [
                    {k: d.get(k) for k in ("filename", "subfolder", "type")} for d in descriptors
                ],
            },
        )

    def cancel(self, external_id: str) -> bool:
        queue = self.client.queue()
        pending = [item[1] for item in queue.get("queue_pending", []) if len(item) > 1]
        if external_id in pending:
            return self.client.delete_queue_items([external_id])
        # Never global-interrupt a shared engine with unknown external work.
        return False
