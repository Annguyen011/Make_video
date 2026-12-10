"""TaskSpec contract (V3 §6)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .models import TaskKind


class TaskSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: TaskKind
    deps: list[str] = Field(default_factory=list)
    request_snapshot: dict = Field(default_factory=dict)
    effective_config_hash: str = ""
    provider_profile: str | None = None
    cache_key: str = ""
    result_asset_ids: list[str] = Field(default_factory=list)
    resource_class: Literal["cpu", "gpu", "io"] = "io"
    consent_refs: list[str] = Field(default_factory=list)
