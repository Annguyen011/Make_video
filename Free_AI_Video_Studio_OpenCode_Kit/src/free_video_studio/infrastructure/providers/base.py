"""Typed provider contracts.

Separate protocols per capability: a speech provider never exposes
``generate_video``. Results always carry provenance metadata and typed errors.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol, runtime_checkable

from ...domain.models import ProviderHealth, VisualMode
from ...domain.providers import ProviderCapabilities
from ...domain.voice import SpeechRequest


@dataclass(frozen=True)
class ResolvedVideoRequest:
    mode: VisualMode
    prompt: str
    negative_prompt: str | None = None
    width: int = 0
    height: int = 0
    fps: float = 30.0
    duration_ms: int | None = None
    seed: int | None = None
    asset_paths: dict[str, list[Path]] = field(default_factory=dict)
    settings: dict = field(default_factory=dict)
    profile_id: str | None = None
    native_preset: str | None = None


@dataclass(frozen=True)
class Submission:
    external_id: str
    accepted_at: datetime
    provider_id: str
    ambiguous: bool = False
    effective: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Snapshot:
    state: str  # queued | running | completed | failed | cancelled | unknown
    stage: str = ""
    progress: float | None = None
    message: str = ""
    retry_after: float | None = None
    outputs: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderResult:
    files: list[Path]
    metadata: dict = field(default_factory=dict)
    usage: dict | None = None


@dataclass(frozen=True)
class ImageRequest:
    prompt: str
    negative_prompt: str | None = None
    width: int = 1024
    height: int = 1024
    seed: int | None = None
    profile_id: str | None = None
    settings: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ImageResult:
    path: Path
    width: int
    height: int
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SpeechResult:
    path: Path
    duration_ms: int
    preset_id: str | None = None
    voice_profile_id: str | None = None
    metadata: dict = field(default_factory=dict)


@runtime_checkable
class VideoProvider(Protocol):
    provider_id: str

    def health(self) -> ProviderHealth: ...
    def capabilities(self) -> ProviderCapabilities: ...
    def validate(self, request: ResolvedVideoRequest) -> None: ...
    def submit(self, request: ResolvedVideoRequest, *, work_dir: Path) -> Submission: ...
    def status(self, external_id: str) -> Snapshot: ...
    def fetch_result(self, external_id: str, target_dir: Path) -> ProviderResult: ...
    def cancel(self, external_id: str) -> bool: ...


@runtime_checkable
class ImageProvider(Protocol):
    provider_id: str

    def health(self) -> ProviderHealth: ...
    def capabilities(self) -> ProviderCapabilities: ...
    def generate(self, request: ImageRequest, *, work_dir: Path) -> ImageResult: ...


@runtime_checkable
class SpeechProvider(Protocol):
    provider_id: str

    def health(self) -> ProviderHealth: ...
    def list_voices(self) -> list[dict]: ...
    def synthesize(self, request: SpeechRequest, *, work_dir: Path) -> SpeechResult: ...


@runtime_checkable
class Planner(Protocol):
    provider_id: str

    def plan(self, prompt: str, *, scene_count: int | None = None) -> dict: ...
