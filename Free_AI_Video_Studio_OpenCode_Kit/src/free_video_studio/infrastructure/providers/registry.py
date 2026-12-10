"""Provider registry and free-policy-aware selection.

Empty by default: no engine is claimed until a real adapter is configured and
verified. Manual Flow handoff is offered separately, never as a silent
automated fallback.
"""

from __future__ import annotations

from ...domain.errors import ErrorCode, StudioError, err
from ...domain.models import ProviderHealth, VisualMode
from ...domain.policies import ensure_free_policy
from ...domain.providers import ProviderCapabilities
from .base import ImageProvider, Planner, SpeechProvider, VideoProvider


class ProviderRegistry:
    def __init__(self) -> None:
        self.video: dict[str, VideoProvider] = {}
        self.image: dict[str, ImageProvider] = {}
        self.speech: dict[str, SpeechProvider] = {}
        self.planner: Planner | None = None

    def register_video(self, provider: VideoProvider) -> None:
        self.video[provider.provider_id] = provider

    def register_image(self, provider: ImageProvider) -> None:
        self.image[provider.provider_id] = provider

    def register_speech(self, provider: SpeechProvider) -> None:
        self.speech[provider.provider_id] = provider

    # -- selection -----------------------------------------------------
    def _ready_video(self) -> list[VideoProvider]:
        ready = []
        for provider in self.video.values():
            try:
                caps = provider.capabilities()
                if provider.health() != ProviderHealth.READY:
                    continue
                ensure_free_policy(caps.pricing, caps.free_cap_verified_at is not None)
                ready.append(provider)
            except StudioError:
                continue
        return ready

    def video_for(
        self, *, mode: VisualMode | None = None, profile_id: str | None = None
    ) -> VideoProvider:
        ready = self._ready_video()
        if profile_id:
            ready = [p for p in ready if p.provider_id == profile_id]
        if mode is not None:
            ready = [p for p in ready if mode in p.capabilities().modes]
        if not ready:
            raise StudioError(
                code=ErrorCode.NO_VIDEO_ENGINE,
                message_vi="Chưa có engine video nào sẵn sàng.",
                next_action=(
                    "Mở AI Models để kết nối ComfyUI và nạp workflow profile đã xác minh, "
                    "hoặc dùng Ảnh → Video (local) / Google Flow thủ công."
                ),
            )
        # Prefer real AI engines over local fallback when both support the mode.
        ready.sort(key=lambda p: (p.provider_id.startswith("local."), p.provider_id))
        return ready[0]

    def supported_video_modes(self) -> set[VisualMode]:
        modes: set[VisualMode] = set()
        for provider in self._ready_video():
            modes.update(provider.capabilities().modes)
        return modes

    def supported_modes(self) -> set[VisualMode]:
        """Every mode with a READY engine: video and text-to-image.

        This is the gating source for Generate buttons. Do not include merely
        configured/unverified providers.
        """
        video_modes = self.supported_video_modes()
        modes = set(video_modes)
        image_modes: set[VisualMode] = set()
        for provider in self.image.values():
            try:
                if provider.health() == ProviderHealth.READY:
                    caps = provider.capabilities()
                    ensure_free_policy(caps.pricing, caps.free_cap_verified_at is not None)
                    image_modes.update(caps.modes)
            except StudioError:
                continue
        if VisualMode.AUTO_I2V in modes and VisualMode.T2I not in image_modes:
            modes.remove(VisualMode.AUTO_I2V)
        modes.update(image_modes)
        return modes

    def configured_modes(self) -> set[VisualMode]:
        """Modes declared by configured profiles/providers (may not be ready)."""
        modes: set[VisualMode] = set()
        for provider in self.video.values():
            try:
                modes.update(provider.capabilities().modes)
            except Exception:
                continue
        image_modes: set[VisualMode] = set()
        for provider in self.image.values():
            try:
                image_modes.update(provider.capabilities().modes)
            except Exception:
                continue
        if VisualMode.AUTO_I2V in modes and VisualMode.T2I not in image_modes:
            modes.discard(VisualMode.AUTO_I2V)
        modes.update(image_modes)
        return modes

    def image_for(self, profile_id: str | None = None) -> ImageProvider:
        candidates = [
            p
            for p in self.image.values()
            if p.health() == ProviderHealth.READY
            and (
                p.capabilities().pricing.value == "local_no_api_fee"
                or p.capabilities().free_cap_verified_at is not None
            )
            and (profile_id is None or p.provider_id == profile_id)
        ]
        if not candidates:
            raise err(
                ErrorCode.NO_IMAGE_ENGINE,
                "Chưa có engine tạo ảnh nào sẵn sàng.",
                "Thiết lập workflow T2I (FLUX/SDXL) trong AI Models.",
            )
        return sorted(candidates, key=lambda p: p.provider_id)[0]

    def speech_for(self, profile_id: str | None = None) -> SpeechProvider:
        candidates = [
            p
            for p in self.speech.values()
            if p.health() == ProviderHealth.READY
            and (profile_id is None or p.provider_id == profile_id)
        ]
        if not candidates:
            raise err(
                ErrorCode.NO_SPEECH_ENGINE,
                "Chưa có engine giọng đọc local nào sẵn sàng.",
                "Thiết lập VieNeu-TTS trong Cài đặt.",
            )
        return sorted(candidates, key=lambda p: p.provider_id)[0]

    def all_capabilities(self) -> list[ProviderCapabilities]:
        caps: list[ProviderCapabilities] = []
        for provider in [*self.video.values(), *self.image.values(), *self.speech.values()]:
            try:
                caps.append(provider.capabilities())
            except Exception:  # noqa: BLE001 - a broken adapter must not break the UI
                continue
        return caps
