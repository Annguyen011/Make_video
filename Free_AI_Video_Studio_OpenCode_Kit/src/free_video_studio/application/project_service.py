"""Project and scene persistence, revisions and DAG enqueue."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import AppConfig
from ..domain.errors import ErrorCode, err
from ..domain.models import AssetRole, VisualMode
from ..domain.project import ExportConfig, ProjectInput
from ..domain.scene import SceneInput
from ..infrastructure.db.models import Project, Scene, SceneAsset
from ..infrastructure.db.session import Database
from ..infrastructure.providers.registry import ProviderRegistry
from ..infrastructure.storage.paths import WorkspaceLayout, resolve_import_path
from .assets import AssetService
from .dag import PlanEntry, plan_project
from .queue import QueueService


@dataclass(frozen=True)
class ProjectDTO:
    id: str
    title: str
    revision: int
    state: str
    target_duration_ms: int | None
    input: ProjectInput
    created_at: datetime
    updated_at: datetime


class ProjectService:
    def __init__(
        self,
        db: Database,
        layout: WorkspaceLayout,
        queue: QueueService,
        providers: ProviderRegistry,
        assets: AssetService,
        config: AppConfig,
    ) -> None:
        self.db = db
        self.layout = layout
        self.queue = queue
        self.providers = providers
        self.assets = assets
        self.config = config

    # -- persistence ---------------------------------------------------
    def create(self, project: ProjectInput) -> ProjectDTO:
        with self.db.session() as session:
            row = Project(
                id=project.id,
                title=project.title,
                revision=1,
                input_json=project.model_dump(mode="json"),
                target_duration_ms=project.target_duration_ms,
                state="DRAFT",
            )
            session.add(row)
            self._write_scenes(session, project.id, project, existing={})
            session.flush()
            return self._dto(row)

    def update(self, project_id: str, project: ProjectInput) -> ProjectDTO:
        with self.db.session() as session:
            row = session.get(Project, project_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Project không tồn tại.")
            row.revision += 1
            row.title = project.title
            row.input_json = project.model_dump(mode="json")
            row.target_duration_ms = project.target_duration_ms
            existing = {s.id: s for s in session.scalars(select(Scene).where(Scene.project_id == project_id))}
            keep = {s.id for s in project.scenes}
            new_by_id = {s.id: s for s in project.ordered_scenes()}
            changed: set[str] = {sid for sid in existing if sid not in keep}
            for sid, scene_row in existing.items():
                if sid in new_by_id and scene_row.input_json != new_by_id[sid].model_dump(mode="json"):
                    changed.add(sid)
            for scene_id, scene_row in existing.items():
                if scene_id not in keep:
                    session.delete(scene_row)
            self._write_scenes(session, project_id, project, existing=existing)
            session.flush()
            self._cancel_stale_tasks(session, project_id, changed)
            dto = self._dto(row)
        return dto

    def _write_scenes(
        self,
        session: Session,
        project_id: str,
        project: ProjectInput,
        existing: dict[str, Scene],
    ) -> None:
        for idx, scene in enumerate(project.ordered_scenes()):
            payload = scene.model_dump(mode="json")
            payload["ordinal"] = idx
            scene_row = existing.get(scene.id)
            if scene_row is None:
                scene_row = Scene(
                    id=scene.id,
                    project_id=project_id,
                    ordinal=idx,
                    revision=scene.revision,
                    mode=scene.mode.value,
                    input_json=payload,
                    effective_json={},
                    state="DRAFT",
                )
                session.add(scene_row)
                session.flush()
            else:
                if scene_row.input_json != payload:
                    scene_row.revision += 1
                scene_row.ordinal = idx
                scene_row.mode = scene.mode.value
                scene_row.input_json = payload
            session.query(SceneAsset).filter(SceneAsset.scene_id == scene.id).delete()
            for role, ids in scene.asset_roles.items():
                for position, asset_id in enumerate(ids):
                    session.add(
                        SceneAsset(
                            scene_id=scene.id,
                            revision=scene_row.revision,
                            role=role.value,
                            position=position,
                            asset_id=asset_id,
                        )
                    )
            session.flush()

    def _cancel_stale_tasks(
        self, session: Session, project_id: str, changed_scene_ids: set[str]
    ) -> None:
        """Cancel tasks of changed scenes and their descendants only (V326)."""
        from ..domain.models import TERMINAL_TASK_STATES
        from ..infrastructure.db.models import Task, TaskDep

        terminal = [s.value for s in TERMINAL_TASK_STATES]
        tasks = list(
            session.scalars(
                select(Task).where(Task.project_id == project_id, Task.state.notin_(terminal))
            )
        )
        if not tasks:
            return
        ids = {t.id for t in tasks}
        children: dict[str, list[str]] = {}
        for dep in session.scalars(
            select(TaskDep).where(TaskDep.prerequisite_id.in_(ids))
        ):
            children.setdefault(dep.prerequisite_id, []).append(dep.task_id)
        seeds = {t.id for t in tasks if t.scene_id in changed_scene_ids}
        if changed_scene_ids and not seeds:
            # The revision may have changed before any task existed; downstream
            # tasks still need invalidation for consistency.
            seeds = {t.id for t in tasks if t.kind in ("COMPOSE", "QA", "EXPORT")}
        cancel: set[str] = set(seeds)
        frontier = list(seeds)
        while frontier:
            current = frontier.pop()
            for child in children.get(current, []):
                if child not in cancel:
                    cancel.add(child)
                    frontier.append(child)
        for task in tasks:
            if task.id in cancel:
                task.state = "CANCELLED"
                task.version += 1

    # -- queries -------------------------------------------------------
    def get(self, project_id: str) -> ProjectDTO:
        with self.db.session() as session:
            row = session.get(Project, project_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Project không tồn tại.")
            return self._dto(row)

    def list_projects(self, limit: int = 100) -> list[ProjectDTO]:
        with self.db.session() as session:
            rows = session.scalars(
                select(Project).order_by(Project.updated_at.desc()).limit(limit)
            )
            return [self._dto(r) for r in rows]

    def scene_ids(self, project_id: str) -> dict[int, str]:
        with self.db.session() as session:
            rows = session.scalars(select(Scene).where(Scene.project_id == project_id))
            return {r.ordinal: r.id for r in rows}

    @staticmethod
    def _dto(row: Project) -> ProjectDTO:
        return ProjectDTO(
            id=row.id,
            title=row.title,
            revision=row.revision,
            state=row.state,
            target_duration_ms=row.target_duration_ms,
            input=ProjectInput.model_validate(row.input_json),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    # -- enqueue -------------------------------------------------------
    def enqueue(self, project_id: str) -> dict[str, str]:
        dto = self.get(project_id)
        supported = self.providers.supported_modes()
        entries: list[PlanEntry] = plan_project(
            dto.input,
            supported_modes=supported,
            speech_available=bool(self.providers.speech),
            project_id=project_id,
            scene_ids=self.scene_ids(project_id),
        )
        created = self.queue.enqueue_plan([e.as_enqueue_dict() for e in entries])
        with self.db.session() as session:
            row = session.get(Project, project_id)
            if row is not None:
                row.state = "QUEUED"
        return {k: v.id for k, v in created.items()}

    # -- import --------------------------------------------------------
    def import_project_json(self, path: Path, import_root: Path) -> ProjectInput:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return self.project_from_import(data, import_root)

    def project_from_import(self, data: dict, import_root: Path) -> ProjectInput:
        if data.get("free_only") is not True:
            raise err(
                ErrorCode.PAID_BLOCKED if data.get("free_only") is False else ErrorCode.INVALID_INPUT,
                "Project import phải khai báo free_only=true.",
            )
        if data.get("publish") is not False:
            raise err(ErrorCode.INVALID_INPUT, "Project import phải publish=false.")
        export_raw = data.get("export") or {}
        export = ExportConfig.model_validate(export_raw)
        scenes_raw = data.get("scenes") or []
        if not scenes_raw:
            raise err(ErrorCode.INVALID_INPUT, "Project import không có scene nào.")
        if len(scenes_raw) > self.config.max_batch_size:
            raise err(ErrorCode.INVALID_INPUT, f"Tối đa {self.config.max_batch_size} scene.")
        scenes: list[SceneInput] = []
        for idx, raw in enumerate(scenes_raw):
            roles: dict[AssetRole, list[str]] = {}
            for role_name, paths in (raw.get("assets") or {}).items():
                role = _role_from_import_name(role_name)
                ids = []
                for rel in paths:
                    source = resolve_import_path(import_root, rel)
                    if not source.is_file():
                        raise err(ErrorCode.FILE_MISSING, f"Thiếu tệp: {rel}")
                    ids.append(self.assets.import_file(source).id)
                roles[role] = ids
            scenes.append(
                SceneInput(
                    id=str(uuid.uuid4()),
                    ordinal=idx,
                    revision=1,
                    mode=VisualMode(raw["mode"]),
                    prompt=raw["prompt"],
                    negative_prompt=raw.get("negative_prompt"),
                    image_prompt=raw.get("image_prompt"),
                    motion_prompt=raw.get("motion_prompt"),
                    asset_roles=roles,
                    requested_duration_ms=raw.get("duration_ms"),
                    aspect_ratio=raw.get("aspect_ratio") or export.aspect_ratio,
                    seed=raw.get("seed"),
                    provider_preference=raw.get("provider") or "auto",
                    narration_text=raw.get("narration_text"),
                    voice_profile_id=raw.get("voice_profile_id"),
                    settings_json={"display_name": raw.get("name", f"Cảnh {idx + 1}")},
                )
            )
        return ProjectInput(
            id=str(uuid.uuid4()),
            title=data.get("title") or "Dự án",
            mode="project",
            target_duration_ms=data.get("target_duration_ms"),
            export=export,
            scenes=scenes,
            free_only=True,
            publish=False,
        )


def _role_from_import_name(name: str) -> AssetRole:
    mapping = {
        "start_image": AssetRole.START_IMAGE,
        "end_image": AssetRole.END_IMAGE,
        "subject_image": AssetRole.SUBJECT_IMAGE,
        "background_image": AssetRole.REFERENCE_IMAGE,
        "source_video": AssetRole.SOURCE_VIDEO,
        "motion_video": AssetRole.MOTION_VIDEO,
        "reference_images": AssetRole.REFERENCE_IMAGE,
        "reference_image": AssetRole.REFERENCE_IMAGE,
        "mask": AssetRole.MASK,
    }
    if name not in mapping:
        raise err(ErrorCode.INVALID_INPUT, f"Asset role không hỗ trợ: {name}")
    return mapping[name]
