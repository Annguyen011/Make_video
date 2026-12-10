"""Project export bundles: final.mp4, optional no_music/srt, manifest, QA, credits."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ..config import AppConfig
from ..domain.project import ProjectInput
from ..infrastructure.db.models import ExportRecord
from ..infrastructure.db.session import Database
from ..infrastructure.storage.atomic import atomic_copy
from ..infrastructure.storage.manifest import (
    AI_DISCLOSURE_VI,
    AssetManifest,
    QaReport,
    SceneManifest,
    write_credits,
    write_manifest,
    write_qa_report,
)
from ..infrastructure.storage.paths import WorkspaceLayout
from .assets import AssetService


@dataclass(frozen=True)
class ExportResult:
    export_dir: Path
    manifest_path: Path
    final_path: Path
    export_dir_relative: str
    final_relative: str


class ExportService:
    def __init__(
        self,
        db: Database,
        layout: WorkspaceLayout,
        config: AppConfig,
        assets: AssetService,
    ) -> None:
        self.db = db
        self.layout = layout
        self.config = config
        self.assets = assets

    def export_project(
        self,
        *,
        project_snapshot: dict,
        final_asset_id: str,
        no_music_asset_id: str | None = None,
        srt_asset_id: str | None = None,
        qa_report: dict | None = None,
    ) -> ExportResult:
        final = self.assets.get(final_asset_id)
        project: ProjectInput | None = None
        if project_snapshot:
            project = ProjectInput.model_validate(project_snapshot)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        base = project.id if project else "assembly"
        export_dir = self.layout.root / "exports" / base / stamp
        suffix = 1
        while export_dir.exists():
            export_dir = self.layout.root / "exports" / base / f"{stamp}_{suffix}"
            suffix += 1
        export_dir.mkdir(parents=True, exist_ok=False)
        final_path = atomic_copy(final.absolute_path, export_dir / "final.mp4")
        if no_music_asset_id:
            no_music = self.assets.get(no_music_asset_id)
            atomic_copy(no_music.absolute_path, export_dir / "no_music.mp4")
        if srt_asset_id:
            srt = self.assets.get(srt_asset_id)
            atomic_copy(srt.absolute_path, export_dir / "subtitles.srt")

        scenes: list[SceneManifest] = []
        if project is not None:
            for idx, scene in enumerate(project.ordered_scenes()):
                scenes.append(
                    SceneManifest(
                        scene_id=scene.id,
                        ordinal=idx,
                        mode=scene.mode.value,
                        seed=scene.seed,
                        prompt_original=scene.prompt,
                        notes=(scene.settings_json or {}).get("display_name"),
                    )
                )
        voice_rights = "none"
        if project is not None and any(s.audio_mode.value != "none" for s in project.scenes):
            voice_rights = "consent recorded in voice_profiles"
        manifest = AssetManifest(
            origin="ai",
            project_id=project.id if project else None,
            project_title=project.title if project else None,
            project_revision=None,
            export_mode=project.mode.value if project else "assembly",
            scenes=scenes,
            final_sha256=final.sha256,
            final_width=final.width,
            final_height=final.height,
            final_duration_ms=final.duration_ms,
            srt_sha256=self.assets.get(srt_asset_id).sha256 if srt_asset_id else None,
            missing_scenes=[],
            partial=False,
            ai_disclosure=AI_DISCLOSURE_VI,
            rights_summary={
                "music": "none" if not no_music_asset_id else "see no_music output",
                "voice": voice_rights,
                "note": "Người dùng chịu trách nhiệm kiểm tra quyền trước khi đăng tải.",
            },
            tests=["export:ffprobe", "export:sha256"],
        )
        manifest_path = write_manifest(export_dir / "manifest.json", manifest)
        qa_data = qa_report or {}
        qa = QaReport(
            final_path_hash=qa_data.get("sha256"),
            duration_ms=qa_data.get("duration_ms"),
            width=qa_data.get("width"),
            height=qa_data.get("height"),
            fps=qa_data.get("fps"),
            video_codec=qa_data.get("video_codec"),
            audio_codec=qa_data.get("audio_codec"),
            has_audio=bool(qa_data.get("has_audio", False)),
            decodable=bool(qa_data.get("decodable", False)),
            srt_monotonic=qa_data.get("srt_monotonic"),
            srt_last_ms=qa_data.get("srt_last_ms"),
            checks=[{"source": "compose_qa", "decodable": bool(qa_data.get("decodable"))}],
        )
        write_qa_report(export_dir / "qa_report.json", qa)
        credit_lines = [
            "Free AI Video Studio V3",
            f"Project: {project.title if project else 'Assembly'}",
            AI_DISCLOSURE_VI,
        ]
        write_credits(export_dir / "credits.txt", credit_lines)

        with self.db.session() as session:
            session.add(
                ExportRecord(
                    project_id=project.id if project else None,
                    project_revision=None,
                    final_asset_id=final.id,
                    no_music_asset_id=no_music_asset_id,
                    srt_asset_id=srt_asset_id,
                    manifest_path=self.layout.relative(manifest_path),
                    rights_state="UNVERIFIED",
                    qa_state="PASS" if qa.decodable else "PENDING",
                )
            )
        return ExportResult(
            export_dir=export_dir,
            manifest_path=manifest_path,
            final_path=final_path,
            export_dir_relative=self.layout.relative(export_dir),
            final_relative=self.layout.relative(final_path),
        )
