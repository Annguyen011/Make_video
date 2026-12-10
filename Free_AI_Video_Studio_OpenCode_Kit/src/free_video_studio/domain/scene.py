"""SceneInput contract (V3 §6).

Strict: extra fields are forbidden. Required asset roles are validated per
mode; incompatible roles are rejected before any provider submit.
"""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .models import AssetRole, AudioMode, VisualMode, required_roles

ALLOWED_ROLES: dict[VisualMode, frozenset[AssetRole]] = {
    VisualMode.T2I: frozenset(),
    VisualMode.T2V: frozenset({AssetRole.SUBJECT_IMAGE, AssetRole.REFERENCE_IMAGE}),
    VisualMode.I2V: frozenset({AssetRole.START_IMAGE, AssetRole.END_IMAGE}),
    VisualMode.AUTO_I2V: frozenset({AssetRole.SUBJECT_IMAGE, AssetRole.REFERENCE_IMAGE}),
    VisualMode.V2V: frozenset({AssetRole.SOURCE_VIDEO, AssetRole.MASK}),
    VisualMode.MOTION_TRANSFER: frozenset({AssetRole.SUBJECT_IMAGE, AssetRole.MOTION_VIDEO}),
    VisualMode.REFERENCE_TO_VIDEO: frozenset(
        {AssetRole.REFERENCE_IMAGE, AssetRole.START_IMAGE, AssetRole.END_IMAGE}
    ),
    VisualMode.FIRST_LAST: frozenset({AssetRole.START_IMAGE, AssetRole.END_IMAGE}),
    VisualMode.EXTEND: frozenset({AssetRole.SOURCE_VIDEO}),
}

MAX_PROMPT_CHARS = 8000


def _uuid_str(value: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"ID không phải UUID hợp lệ: {value!r}") from exc


class SceneInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    revision: int = Field(default=1, ge=1)
    ordinal: int = Field(default=0, ge=0)
    mode: VisualMode
    prompt: str = Field(min_length=1, max_length=MAX_PROMPT_CHARS)
    negative_prompt: str | None = Field(default=None, max_length=MAX_PROMPT_CHARS)
    image_prompt: str | None = Field(default=None, max_length=MAX_PROMPT_CHARS)
    motion_prompt: str | None = Field(default=None, max_length=MAX_PROMPT_CHARS)
    asset_roles: dict[AssetRole, list[str]] = Field(default_factory=dict)
    requested_duration_ms: int | None = Field(default=None, ge=500, le=120_000)
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    native_preset: str | None = None
    provider_preference: str = "auto"
    image_profile: str | None = None
    audio_mode: AudioMode = AudioMode.NONE
    narration_text: str | None = None
    voice_profile_id: str | None = None
    narration_asset_id: str | None = None
    audio_timing: Literal["fit_video", "extend_video", "manual"] = "fit_video"
    settings_json: dict = Field(default_factory=dict)
    allow_auto_image_approval: bool = False

    @field_validator("prompt")
    @classmethod
    def _prompt_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Prompt không được để trống.")
        return value

    @field_validator("asset_roles")
    @classmethod
    def _validate_roles(cls, value: dict[AssetRole, list[str]]) -> dict[AssetRole, list[str]]:
        out: dict[AssetRole, list[str]] = {}
        for role, ids in value.items():
            if not isinstance(role, AssetRole):
                role = AssetRole(role)
            if not ids:
                raise ValueError(f"Role {role.value} cần ít nhất một asset.")
            out[role] = [_uuid_str(i) for i in ids]
        return out

    @field_validator("id", "voice_profile_id", "narration_asset_id")
    @classmethod
    def _validate_optional_uuid(cls, value: str | None) -> str | None:
        return None if value is None else _uuid_str(value)

    @model_validator(mode="after")
    def _cross_fields(self) -> "SceneInput":
        roles = set(self.asset_roles)
        allowed = ALLOWED_ROLES[self.mode]
        missing = set(required_roles(self.mode)) - roles
        if missing:
            names = ", ".join(sorted(r.value for r in missing))
            raise ValueError(f"Mode {self.mode.value} thiếu asset bắt buộc: {names}")
        incompatible = roles - allowed
        if incompatible:
            names = ", ".join(sorted(r.value for r in incompatible))
            raise ValueError(f"Mode {self.mode.value} không hỗ trợ role: {names}")
        if self.image_prompt and self.mode not in (VisualMode.AUTO_I2V, VisualMode.T2I):
            raise ValueError("image_prompt chỉ dùng cho auto_i2v/t2i.")
        if self.motion_prompt and self.mode not in (
            VisualMode.MOTION_TRANSFER,
            VisualMode.V2V,
            VisualMode.T2V,
            VisualMode.I2V,
            VisualMode.AUTO_I2V,
            VisualMode.REFERENCE_TO_VIDEO,
            VisualMode.FIRST_LAST,
            VisualMode.EXTEND,
        ):
            raise ValueError(f"motion_prompt không hợp lệ cho mode {self.mode.value}.")
        if self.audio_mode != AudioMode.NONE:
            if not (self.narration_text or "").strip():
                raise ValueError("audio_mode đang bật nhưng thiếu narration_text.")
            if self.audio_mode in (AudioMode.PRESET, AudioMode.CLONE) and not self.voice_profile_id:
                raise ValueError("audio_mode preset/clone cần voice_profile_id.")
            if self.audio_mode == AudioMode.IMPORTED and not self.narration_asset_id:
                raise ValueError("audio_mode imported cần narration_asset_id.")
        return self
