"""ProviderCapabilities contract (V3 §6). Capabilities are declared by the
adapter from verified configuration, never inferred from a model name."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field

from .models import (
    AssetKind,
    AssetRole,
    DataLocation,
    Pricing,
    ProviderHealth,
    VisualMode,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ProviderCapabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: str
    modes: list[VisualMode] = Field(default_factory=list)
    input_roles: list[AssetRole] = Field(default_factory=list)
    supported_combinations: list[dict] = Field(default_factory=list)
    max_refs: int = 1
    supported_video_durations_ms: list[int] = Field(default_factory=list)
    supported_fps: list[float] = Field(default_factory=list)
    supported_resolutions: list[list[int]] = Field(default_factory=list)
    control_types: list[str] = Field(default_factory=list)
    model_revision: str | None = None
    output_kinds: list[AssetKind] = Field(default_factory=list)
    native_audio: bool = False
    speech_languages: list[str] = Field(default_factory=list)
    preset_ids: list[str] = Field(default_factory=list)
    clone_requirements: dict = Field(default_factory=dict)
    data_location: DataLocation = DataLocation.LOCAL
    pricing: Pricing = Pricing.UNKNOWN
    free_cap_verified_at: datetime | None = None
    health: ProviderHealth = ProviderHealth.UNVERIFIED
    docs_url: str = ""
    license_reference: str | None = None
    checked_at: datetime = Field(default_factory=_now)

    def supports_mode(self, mode: VisualMode) -> bool:
        return mode in self.modes and self.health == ProviderHealth.READY
