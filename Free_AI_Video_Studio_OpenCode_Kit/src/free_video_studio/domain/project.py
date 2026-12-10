"""ProjectInput contract (V3 §6)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import ProjectMode
from .scene import SceneInput


def _uuid_str(value: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"ID không phải UUID hợp lệ: {value!r}") from exc


class ExportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    width: int = Field(default=1080, ge=2, le=7680)
    height: int = Field(default=1920, ge=2, le=7680)
    fps: int = Field(default=30, ge=1, le=120)
    music_mode: Literal["none", "verified_import"] = "none"
    subtitles: bool = True

    @model_validator(mode="after")
    def _even_dimensions(self) -> "ExportConfig":
        if self.width % 2 or self.height % 2:
            raise ValueError("Kích thước xuất phải là số chẵn (yuv420p).")
        return self


class ProjectInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str = Field(min_length=1, max_length=255)
    mode: ProjectMode = ProjectMode.PROJECT
    global_prompt: str | None = None
    target_duration_ms: int | None = Field(default=None, ge=1000, le=3_600_000)
    export: ExportConfig = Field(default_factory=ExportConfig)
    scenes: list[SceneInput] = Field(min_length=1, max_length=30)
    free_only: Literal[True] = True
    publish: Literal[False] = False

    @model_validator(mode="after")
    def _unique_scenes(self) -> "ProjectInput":
        ids = [s.id for s in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError("Scene id bị trùng trong project.")
        # List order is authoritative for an input document: ordinals are
        # derived so drag/drop order survives without duplicated defaults.
        for idx, scene in enumerate(self.scenes):
            scene.ordinal = idx
        return self

    def ordered_scenes(self) -> list[SceneInput]:
        return sorted(self.scenes, key=lambda s: s.ordinal)
