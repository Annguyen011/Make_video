"""SpeechRequest contract (V3 §6) and consent rules."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SpeechRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=20_000)
    locale: Literal["vi-VN"] = "vi-VN"
    preset_id: str | None = None
    voice_profile_id: str | None = None
    engine_profile: str
    reference_asset_id: str | None = None
    transcript: str | None = None
    seed: int | None = Field(default=None, ge=0)
    rate: float | None = Field(default=None, ge=0.5, le=2.0)
    output_format: Literal["wav"] = "wav"

    @model_validator(mode="after")
    def _exactly_one_voice(self) -> "SpeechRequest":
        if (self.preset_id is None) == (self.voice_profile_id is None):
            raise ValueError("Cần đúng một trong preset_id hoặc voice_profile_id.")
        if not self.text.strip():
            raise ValueError("Nội dung đọc không được để trống.")
        return self
