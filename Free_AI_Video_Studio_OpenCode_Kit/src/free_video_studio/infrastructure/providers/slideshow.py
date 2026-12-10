"""Local no-AI fallback: turn a still image into a real MP4 via FFmpeg.

This is NOT generative AI. It creates a simple motion video (slow zoom/pan)
from a user-provided image so the app can produce a real video without any
external engine/API. Provenance is marked as local_render.
"""

from __future__ import annotations

import random
from datetime import datetime, timezone
from pathlib import Path

from ...domain.errors import ErrorCode, err
from ...domain.models import (
    AssetKind,
    AssetRole,
    DataLocation,
    Pricing,
    ProviderHealth,
    VisualMode,
)
from ...domain.providers import ProviderCapabilities
from ..media.ffmpeg import image_to_video
from ..media.images import normalize_image_file
from .base import ProviderResult, ResolvedVideoRequest, Snapshot, Submission


class LocalSlideshowProvider:
    provider_id = "local.slideshow"

    def health(self) -> ProviderHealth:
        from shutil import which

        return ProviderHealth.READY if which("ffmpeg") else ProviderHealth.UNREACHABLE

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id=self.provider_id,
            modes=[VisualMode.I2V],
            input_roles=[AssetRole.START_IMAGE],
            max_refs=1,
            # Any duration in 1-15s is accepted by validate(); list common values for UI.
            supported_video_durations_ms=list(range(1000, 15001, 250)),
            supported_fps=[24.0, 30.0],
            supported_resolutions=[[720, 1280], [1080, 1920], [1280, 720], [1920, 1080], [1080, 1080]],
            model_revision="ffmpeg-slideshow-v1",
            output_kinds=[AssetKind.VIDEO],
            native_audio=False,
            data_location=DataLocation.LOCAL,
            pricing=Pricing.LOCAL_NO_API_FEE,
            health=self.health(),
            license_reference="Local FFmpeg render (no AI model)",
            checked_at=datetime.now(timezone.utc),
        )

    def validate(self, request: ResolvedVideoRequest) -> None:
        if request.mode != VisualMode.I2V:
            raise err(ErrorCode.UNSUPPORTED_MODE, "Local slideshow chỉ hỗ trợ Ảnh → Video (I2V).")
        paths = request.asset_paths.get(AssetRole.START_IMAGE.value) or []
        if not paths:
            raise err(ErrorCode.INVALID_INPUT, "Chọn một ảnh để tạo video local.")
        path = Path(paths[0])
        if not path.is_file():
            raise err(ErrorCode.FILE_MISSING, f"Không thấy ảnh: {path.name}")
        duration = request.duration_ms or 5000
        if not (1000 <= duration <= 15000):
            raise err(
                ErrorCode.UNSUPPORTED_SETTING,
                f"Chế độ local hỗ trợ thời lượng 1000–15000 ms (nhận {duration} ms).",
                "Chọn thời lượng trong khoảng hỗ trợ, hoặc dùng ComfyUI cho thời lượng khác.",
            )
        # Validate image is readable.
        normalize_image_file(path)

    def submit(self, request: ResolvedVideoRequest, *, work_dir: Path) -> Submission:
        self.validate(request)
        work_dir.mkdir(parents=True, exist_ok=True)
        source = Path(request.asset_paths[AssetRole.START_IMAGE.value][0])
        seed = request.seed if request.seed is not None else random.SystemRandom().randint(0, 2**32 - 1)
        duration_ms = request.duration_ms or 5000
        width = request.width or 1080
        height = request.height or 1920
        fps = int(request.fps or 30)
        # Store request for fetch_result; local provider completes synchronously.
        out = work_dir / "slideshow.mp4"
        image_to_video(
            source,
            out,
            width=width,
            height=height,
            duration_ms=duration_ms,
            fps=fps,
            seed=seed,
        )
        meta = work_dir / "result.txt"
        meta.write_text(str(out), encoding="utf-8")
        return Submission(
            external_id=f"local:{out.name}",
            accepted_at=datetime.now(timezone.utc),
            provider_id=self.provider_id,
            effective={
                "engine": "ffmpeg-slideshow",
                "seed": seed,
                "duration_ms": duration_ms,
                "width": width,
                "height": height,
                "fps": fps,
                "note": "Local motion render from still image (not generative AI).",
            },
        )

    def status(self, external_id: str) -> Snapshot:
        # Synchronous local job.
        return Snapshot(state="completed", stage="done", progress=1.0)

    def fetch_result(self, external_id: str, target_dir: Path) -> ProviderResult:
        # submit() already wrote to work_dir; worker passes work_dir/result as target_dir.
        # The file is in target_dir.parent (work_dir).
        work_dir = target_dir.parent
        out = work_dir / "slideshow.mp4"
        if not out.is_file():
            # fallback: look around
            candidates = sorted(work_dir.glob("*.mp4"))
            if candidates:
                out = candidates[-1]
        if not out.is_file():
            raise err(ErrorCode.PROVIDER_OUTPUT_MISSING, "Không tạo được video local.")
        return ProviderResult(files=[out], metadata={"engine": "ffmpeg-slideshow", "generative": False})

    def cancel(self, external_id: str) -> bool:
        return False
