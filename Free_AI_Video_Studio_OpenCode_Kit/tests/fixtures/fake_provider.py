"""Test-only fake providers. Never registered in production."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import (
    AssetKind,
    DataLocation,
    Pricing,
    ProviderHealth,
    VisualMode,
)
from free_video_studio.domain.providers import ProviderCapabilities
from free_video_studio.domain.voice import SpeechRequest
from free_video_studio.infrastructure.providers.base import (
    ImageRequest,
    ImageResult,
    ProviderResult,
    ResolvedVideoRequest,
    Snapshot,
    SpeechResult,
    Submission,
)

from .media import make_clip


class FakeVideoProvider:
    def __init__(
        self,
        tmp_dir: Path,
        *,
        modes=None,
        fail_submit: str | None = None,
        provider_id: str = "test.fake.video",
        pricing: Pricing = Pricing.LOCAL_NO_API_FEE,
        free_cap_verified_at=None,
    ) -> None:
        self.tmp_dir = tmp_dir
        self.modes = modes or [VisualMode.T2V, VisualMode.I2V, VisualMode.AUTO_I2V]
        self.fail_submit = fail_submit
        self.provider_id = provider_id
        self.pricing = pricing
        self.free_cap_verified_at = free_cap_verified_at
        self.submitted: list[ResolvedVideoRequest] = []
        self._status_calls: dict[str, int] = {}

    def health(self) -> ProviderHealth:
        return ProviderHealth.READY

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id=self.provider_id,
            modes=list(self.modes),
            input_roles=[],
            supported_video_durations_ms=[1000],
            supported_fps=[30],
            supported_resolutions=[[320, 568]],
            output_kinds=[AssetKind.VIDEO],
            data_location=DataLocation.LOCAL,
            pricing=self.pricing,
            free_cap_verified_at=self.free_cap_verified_at,
            health=ProviderHealth.READY,
        )

    def validate(self, request: ResolvedVideoRequest) -> None:
        if request.mode not in self.modes:
            raise StudioError(
                ErrorCode.UNSUPPORTED_MODE, f"Fake provider không hỗ trợ {request.mode}"
            )

    def submit(self, request: ResolvedVideoRequest, *, work_dir: Path) -> Submission:
        if self.fail_submit == "unknown":
            raise StudioError(ErrorCode.SUBMISSION_UNKNOWN, "mất kết nối sau khi gửi")
        if self.fail_submit:
            raise StudioError(ErrorCode.GENERATION_FAILED, self.fail_submit)
        self.submitted.append(request)
        return Submission(
            external_id=f"ext-{uuid.uuid4().hex[:8]}",
            accepted_at=datetime.now(timezone.utc),
            provider_id=self.provider_id,
        )

    def status(self, external_id: str) -> Snapshot:
        count = self._status_calls.get(external_id, 0)
        self._status_calls[external_id] = count + 1
        if count == 0:
            return Snapshot(state="running", stage="sampling", progress=0.5)
        return Snapshot(state="completed", stage="done", progress=1.0)

    def fetch_result(self, external_id: str, target_dir: Path) -> ProviderResult:
        target_dir.mkdir(parents=True, exist_ok=True)
        out = make_clip(target_dir / "raw.mp4", width=320, height=568, duration=1)
        return ProviderResult(
            files=[out],
            metadata={"provider_id": self.provider_id, "external_id": external_id},
        )

    def cancel(self, external_id: str) -> bool:
        return True


class FakeImageProvider:
    provider_id = "test.fake.image"

    def __init__(self, tmp_dir: Path) -> None:
        self.tmp_dir = tmp_dir

    def health(self) -> ProviderHealth:
        return ProviderHealth.READY

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id=self.provider_id,
            modes=[VisualMode.T2I],
            supported_resolutions=[[256, 256]],
            output_kinds=[AssetKind.IMAGE],
            data_location=DataLocation.LOCAL,
            pricing=Pricing.LOCAL_NO_API_FEE,
            health=ProviderHealth.READY,
        )

    def generate(self, request: ImageRequest, *, work_dir: Path) -> ImageResult:
        from PIL import Image

        work_dir.mkdir(parents=True, exist_ok=True)
        path = work_dir / f"image-{uuid.uuid4().hex[:6]}.png"
        Image.new("RGB", (256, 256), (40, 90, 160)).save(path)
        return ImageResult(path=path, width=256, height=256, metadata={"seed": request.seed})


class FakeSpeechProvider:
    provider_id = "test.fake.speech"

    def health(self) -> ProviderHealth:
        return ProviderHealth.READY

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id=self.provider_id,
            output_kinds=[AssetKind.AUDIO],
            speech_languages=["vi-VN"],
            preset_ids=["giọng-nữ", "giọng-nam"],
            data_location=DataLocation.LOCAL,
            pricing=Pricing.LOCAL_NO_API_FEE,
            health=ProviderHealth.READY,
        )

    def list_voices(self) -> list[dict]:
        return [{"id": "giọng-nữ", "language": "vi-VN"}]

    def synthesize(self, request: SpeechRequest, *, work_dir: Path) -> SpeechResult:
        from free_video_studio.infrastructure.media.ffmpeg import create_silence_wav

        work_dir.mkdir(parents=True, exist_ok=True)
        path = work_dir / "speech.wav"
        create_silence_wav(path, duration_ms=900)
        return SpeechResult(
            path=path,
            duration_ms=900,
            preset_id=request.preset_id,
            voice_profile_id=request.voice_profile_id,
        )
