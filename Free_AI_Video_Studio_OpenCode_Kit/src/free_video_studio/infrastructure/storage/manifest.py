"""Versioned output manifests and export side files.

Manifests never contain secrets, raw voice samples/embeddings/transcripts or
absolute user paths. Prompts are included only when the user asks for them.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .atomic import atomic_write_text

AI_DISCLOSURE_VI = (
    "Nội dung này được tạo/hỗ trợ bằng công cụ AI tạo sinh. Hãy kiểm tra và khai báo "
    "nội dung AI khi đăng tải theo quy định của nền tảng."
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SceneManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_id: str
    ordinal: int
    mode: str
    provider_id: str | None = None
    provider_claim: str | None = None
    origin: str = "ai_generated"
    native_width: int | None = None
    native_height: int | None = None
    native_duration_ms: int | None = None
    native_fps: str | None = None
    export_width: int | None = None
    export_height: int | None = None
    seed: int | None = None
    model_revision: str | None = None
    graph_revision: str | None = None
    input_sha256: list[str] = Field(default_factory=list)
    output_sha256: str | None = None
    prompt_original: str | None = None
    prompt_effective: str | None = None
    rights_status: str = "UNVERIFIED"
    attribution: str | None = None
    voice_consent_id: str | None = None
    missing: bool = False
    notes: str | None = None


class AssetManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = 3
    origin: str = "ai"
    app_version: str = "3.0.0"
    project_id: str | None = None
    project_title: str | None = None
    project_revision: int | None = None
    export_mode: str = "project"
    scenes: list[SceneManifest] = Field(default_factory=list)
    final_sha256: str | None = None
    final_width: int | None = None
    final_height: int | None = None
    final_duration_ms: int | None = None
    srt_sha256: str | None = None
    narration_sha256: str | None = None
    missing_scenes: list[int] = Field(default_factory=list)
    partial: bool = False
    ai_disclosure: str = AI_DISCLOSURE_VI
    rights_summary: dict = Field(default_factory=dict)
    tests: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=_now_iso)

    def sanitized(self) -> dict:
        data = self.model_dump()
        data.pop("absolute_path", None)
        return data


def write_manifest(path: Path, manifest: AssetManifest) -> Path:
    return atomic_write_text(
        path, json.dumps(manifest.model_dump(), ensure_ascii=False, indent=2)
    )


def read_manifest(path: Path) -> AssetManifest:
    return AssetManifest.model_validate_json(Path(path).read_text(encoding="utf-8"))


def write_credits(path: Path, lines: list[str]) -> Path:
    return atomic_write_text(path, "\n".join(lines).rstrip() + "\n")


class QaReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    final_path_hash: str | None = None
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    fps: str | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    has_audio: bool = False
    decodable: bool = False
    srt_monotonic: bool | None = None
    srt_last_ms: int | None = None
    checks: list[dict] = Field(default_factory=list)
    generated_at: str = Field(default_factory=_now_iso)


def write_qa_report(path: Path, report: QaReport) -> Path:
    return atomic_write_text(
        path, json.dumps(report.model_dump(), ensure_ascii=False, indent=2)
    )
