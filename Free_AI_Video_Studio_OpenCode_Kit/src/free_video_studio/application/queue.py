"""Durable task queue with optimistic concurrency (SQLite CAS on version).

Single source of truth: the V3 ``tasks`` tables. Every state change appends to
the task's attempt/version history; no duplicate submission is possible from a
double click because a claim requires ``state='QUEUED' AND version=expected``.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..domain.errors import ErrorCode, StudioError, err
from ..domain.models import (
    ACTIVE_TASK_STATES,
    TASK_TRANSITIONS,
    TERMINAL_TASK_STATES,
    TaskKind,
    TaskState,
)
from ..infrastructure.db.models import Project, Task, TaskAttempt, TaskDep, TaskOutput
from ..infrastructure.db.session import Database


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class TaskDTO:
    id: str
    project_id: str | None
    scene_id: str | None
    scene_revision: int | None
    batch_id: str | None
    kind: str
    state: str
    request_json: dict
    effective_json: dict
    cache_key: str | None
    version: int
    progress: float | None
    stage: str | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_row(cls, row: Task) -> "TaskDTO":
        return cls(
            id=row.id,
            project_id=row.project_id,
            scene_id=row.scene_id,
            scene_revision=row.scene_revision,
            batch_id=row.batch_id,
            kind=row.kind,
            state=row.state,
            request_json=row.request_json or {},
            effective_json=row.effective_json or {},
            cache_key=row.cache_key,
            version=row.version,
            progress=row.progress,
            stage=row.stage,
            error_code=row.error_code,
            error_message=row.error_message,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )


def cache_key_for(
    kind: str,
    request: dict,
    *,
    input_hashes: list[str] | None = None,
    provider_revision: str | None = None,
    graph_hash: str | None = None,
    effective_params: dict | None = None,
    consent_state: str | None = None,
) -> str:
    payload = {
        "kind": kind,
        "request": request,
        "inputs": sorted(input_hashes or []),
        "provider_revision": provider_revision,
        "graph_hash": graph_hash,
        "effective": effective_params or {},
        "consent": consent_state,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


class QueueService:
    def __init__(self, db: Database) -> None:
        self.db = db

    # -- enqueue -------------------------------------------------------
    def enqueue(
        self,
        kind: TaskKind | str,
        request: dict,
        *,
        project_id: str | None = None,
        scene_id: str | None = None,
        scene_revision: int | None = None,
        batch_id: str | None = None,
        deps: list[str] | None = None,
        provider_profile: str | None = None,
        cache_key: str | None = None,
        resource_class: str = "io",
        consent_refs: list[str] | None = None,
        effective: dict | None = None,
    ) -> TaskDTO:
        entry = {
            "key": "single",
            "kind": TaskKind(kind) if isinstance(kind, str) else kind,
            "request": request,
            "deps": tuple(deps or ()),
            "project_id": project_id,
            "scene_id": scene_id,
            "scene_revision": scene_revision,
            "batch_id": batch_id,
            "provider_profile": provider_profile,
            "cache_key": cache_key,
            "resource_class": resource_class,
            "consent_refs": tuple(consent_refs or ()),
            "effective": effective or {},
        }
        return self.enqueue_plan([entry])["single"]

    def enqueue_plan(self, entries: list[dict]) -> dict[str, TaskDTO]:
        """Insert a whole acyclic plan in one transaction.

        Requests may reference sibling tasks with ``$task:<key>`` placeholders;
        they are resolved to persisted UUIDs after all rows exist.
        """
        if not entries:
            return {}
        keys = [e["key"] for e in entries]
        if len(keys) != len(set(keys)):
            raise err(ErrorCode.INVALID_INPUT, "Plan có key trùng.")
        key_set = set(keys)
        with self.db.session() as session:
            # Validate deps refer to this plan or existing same-project tasks.
            for entry in entries:
                for dep in entry["deps"]:
                    if dep not in key_set:
                        row = session.get(Task, dep)
                        if row is None:
                            raise err(ErrorCode.NOT_FOUND, f"Không thấy task phụ thuộc {dep}.")
                        if entry.get("project_id") and row.project_id != entry["project_id"]:
                            raise err(
                                ErrorCode.INVALID_INPUT,
                                "Task phụ thuộc thuộc project khác.",
                            )
            from .dag import resolve_placeholders, topological_order

            edges = {e["key"]: list(e["deps"]) for e in entries}
            for dep_list in list(edges.values()):
                for dep in dep_list:
                    edges.setdefault(dep, [])
            topological_order(edges)
            terminal = [s.value for s in TERMINAL_TASK_STATES]
            reused: dict[str, Task] = {}
            for entry in entries:
                kind = entry["kind"].value if isinstance(entry["kind"], TaskKind) else str(entry["kind"])
                ck = entry.get("cache_key") or cache_key_for(
                    kind, entry.get("request") or {}, effective_params=entry.get("effective") or {}
                )
                entry["cache_key"] = ck
                existing = session.scalars(
                    select(Task)
                    .where(Task.cache_key == ck, Task.state.notin_(terminal))
                    .order_by(Task.created_at)
                    .limit(1)
                ).first()
                if existing is not None:
                    reused[entry["key"]] = existing
            rows: dict[str, Task] = {}
            for entry in entries:
                if entry["key"] in reused:
                    rows[entry["key"]] = reused[entry["key"]]
                    continue
                task_id = str(uuid.uuid4())
                row = Task(
                    id=task_id,
                    project_id=entry.get("project_id"),
                    scene_id=entry.get("scene_id"),
                    scene_revision=entry.get("scene_revision"),
                    batch_id=entry.get("batch_id"),
                    kind=entry["kind"].value if isinstance(entry["kind"], TaskKind) else str(entry["kind"]),
                    state=TaskState.PENDING.value,
                    request_json=entry.get("request") or {},
                    effective_json=entry.get("effective") or {},
                    cache_key=entry.get("cache_key"),
                    version=0,
                )
                session.add(row)
                rows[entry["key"]] = row
            session.flush()
            id_map = {key: row.id for key, row in rows.items()}
            for entry in entries:
                if entry["key"] in reused:
                    continue
                dep_ids = [id_map.get(d, d) for d in entry["deps"]]
                for dep in dep_ids:
                    session.add(TaskDep(task_id=rows[entry["key"]].id, prerequisite_id=dep))
                row = rows[entry["key"]]
                row.request_json = resolve_placeholders(entry.get("request") or {}, id_map)
                row.state = (
                    TaskState.QUEUED.value
                    if self._deps_ready(session, dep_ids)
                    else TaskState.WAITING_DEPENDENCY.value
                )
            session.flush()
            created = {key: TaskDTO.from_row(row) for key, row in rows.items()}
        return created

    @staticmethod
    def _deps_ready(session: Session, dep_ids: list[str]) -> bool:
        if not dep_ids:
            return True
        rows = list(session.scalars(select(Task).where(Task.id.in_(dep_ids))))
        return len(rows) == len(dep_ids) and all(
            r.state == TaskState.SUCCEEDED.value for r in rows
        )

    # -- queries -------------------------------------------------------
    def get(self, task_id: str) -> TaskDTO:
        with self.db.session() as session:
            row = session.get(Task, task_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, f"Không thấy task {task_id}.")
            return TaskDTO.from_row(row)

    def list_tasks(
        self,
        *,
        states: list[str] | None = None,
        project_id: str | None = None,
        batch_id: str | None = None,
        limit: int = 200,
    ) -> list[TaskDTO]:
        with self.db.session() as session:
            stmt = select(Task)
            if states:
                stmt = stmt.where(Task.state.in_(states))
            if project_id:
                stmt = stmt.where(Task.project_id == project_id)
            if batch_id:
                stmt = stmt.where(Task.batch_id == batch_id)
            stmt = stmt.order_by(Task.created_at.desc()).limit(limit)
            return [TaskDTO.from_row(r) for r in session.scalars(stmt)]

    def deps_of(self, task_id: str) -> list[str]:
        with self.db.session() as session:
            return list(
                session.scalars(
                    select(TaskDep.prerequisite_id).where(TaskDep.task_id == task_id)
                )
            )

    def dependents_of(self, task_id: str) -> list[str]:
        with self.db.session() as session:
            return list(
                session.scalars(select(TaskDep.task_id).where(TaskDep.prerequisite_id == task_id))
            )

    def descendants(self, task_id: str) -> set[str]:
        found: set[str] = set()
        frontier = [task_id]
        while frontier:
            current = frontier.pop()
            for child in self.dependents_of(current):
                if child not in found:
                    found.add(child)
                    frontier.append(child)
        return found

    # -- claim ---------------------------------------------------------
    def claim_next(self, worker_id: str, *, lease_seconds: int = 60) -> TaskDTO | None:
        for _ in range(5):
            with self.db.session() as session:
                self._promote_ready(session)
                row = session.scalars(
                    select(Task)
                    .where(Task.state == TaskState.QUEUED.value)
                    .order_by(Task.created_at)
                    .limit(1)
                ).first()
                if row is None:
                    return None
                expected_version = row.version
                result = session.execute(
                    update(Task)
                    .where(
                        Task.id == row.id,
                        Task.state == TaskState.QUEUED.value,
                        Task.version == expected_version,
                    )
                    .values(
                        state=TaskState.VALIDATING.value,
                        version=expected_version + 1,
                        updated_at=utcnow(),
                    )
                )
                if result.rowcount != 1:
                    continue  # lost the race: try the next queued task
                attempt_no = (
                    session.query(TaskAttempt).filter(TaskAttempt.task_id == row.id).count() + 1
                )
                session.add(
                    TaskAttempt(
                        task_id=row.id,
                        attempt_no=attempt_no,
                        lease_owner=worker_id,
                        lease_expires_at=utcnow() + timedelta(seconds=lease_seconds),
                        heartbeat_at=utcnow(),
                        state=TaskState.VALIDATING.value,
                    )
                )
                session.flush()
                session.refresh(row)
                return TaskDTO.from_row(row)
        return None

    def _promote_ready(self, session: Session) -> None:
        waiting = list(
            session.scalars(
                select(Task).where(Task.state == TaskState.WAITING_DEPENDENCY.value)
            )
        )
        for row in waiting:
            dep_ids = list(
                session.scalars(select(TaskDep.prerequisite_id).where(TaskDep.task_id == row.id))
            )
            dep_rows = (
                list(session.scalars(select(Task).where(Task.id.in_(dep_ids)))) if dep_ids else []
            )
            if any(d.state in (TaskState.FAILED.value, TaskState.CANCELLED.value) for d in dep_rows):
                row.state = TaskState.BLOCKED_DEPENDENCY.value
            elif all(d.state == TaskState.SUCCEEDED.value for d in dep_rows):
                row.state = TaskState.QUEUED.value
            row.version += 1
            row.updated_at = utcnow()
        blocked = list(
            session.scalars(
                select(Task).where(Task.state == TaskState.BLOCKED_DEPENDENCY.value)
            )
        )
        for row in blocked:
            dep_ids = list(
                session.scalars(select(TaskDep.prerequisite_id).where(TaskDep.task_id == row.id))
            )
            dep_rows = (
                list(session.scalars(select(Task).where(Task.id.in_(dep_ids)))) if dep_ids else []
            )
            if dep_ids and all(d.state == TaskState.SUCCEEDED.value for d in dep_rows):
                row.state = TaskState.QUEUED.value
                row.version += 1

    # -- transitions ---------------------------------------------------
    def transition(self, task_id: str, target: TaskState, **fields) -> TaskDTO:
        with self.db.session() as session:
            row = session.get(Task, task_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Task không tồn tại.")
            current = TaskState(row.state)
            if target != current and target not in TASK_TRANSITIONS.get(current, frozenset()):
                raise StudioError(
                    code=ErrorCode.STATE_CONFLICT,
                    message_vi=f"Không thể chuyển task từ {current.value} sang {target.value}.",
                )
            row.state = target.value
            row.version += 1
            row.updated_at = utcnow()
            for key, value in fields.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            attempt = session.scalars(
                select(TaskAttempt)
                .where(TaskAttempt.task_id == task_id)
                .order_by(TaskAttempt.attempt_no.desc())
                .limit(1)
            ).first()
            if attempt is not None:
                attempt.state = target.value
                attempt.heartbeat_at = utcnow()
                if target in TERMINAL_TASK_STATES:
                    attempt.lease_expires_at = None
            session.flush()
            return TaskDTO.from_row(row)

    def heartbeat(self, task_id: str, *, lease_seconds: int = 60, progress: float | None = None,
                  stage: str | None = None) -> None:
        with self.db.session() as session:
            row = session.get(Task, task_id)
            if row is None:
                return
            row.updated_at = utcnow()
            if progress is not None:
                row.progress = max(0.0, min(1.0, progress))
            if stage is not None:
                row.stage = stage
            attempt = session.scalars(
                select(TaskAttempt)
                .where(TaskAttempt.task_id == task_id)
                .order_by(TaskAttempt.attempt_no.desc())
                .limit(1)
            ).first()
            if attempt is not None:
                attempt.heartbeat_at = utcnow()
                attempt.lease_expires_at = utcnow() + timedelta(seconds=lease_seconds)

    def record_submission_intent(self, task_id: str, intent: dict) -> None:
        """Persist intent BEFORE any external side effect (recovery safety)."""
        with self.db.session() as session:
            attempt = session.scalars(
                select(TaskAttempt)
                .where(TaskAttempt.task_id == task_id)
                .order_by(TaskAttempt.attempt_no.desc())
                .limit(1)
            ).first()
            if attempt is None:
                raise err(ErrorCode.STATE_CONFLICT, "Không có attempt để ghi submission intent.")
            attempt.submission_intent = intent
            session.flush()

    def set_external_id(self, task_id: str, external_id: str, intent: dict | None = None) -> None:
        with self.db.session() as session:
            attempt = session.scalars(
                select(TaskAttempt)
                .where(TaskAttempt.task_id == task_id)
                .order_by(TaskAttempt.attempt_no.desc())
                .limit(1)
            ).first()
            if attempt is None:
                raise err(ErrorCode.STATE_CONFLICT, "Không có attempt để ghi external id.")
            attempt.external_id = external_id
            if intent is not None:
                attempt.submission_intent = intent
            session.flush()

    def complete(self, task_id: str, outputs: list[tuple[str, str, int]] | None = None,
                 effective: dict | None = None) -> TaskDTO:
        with self.db.session() as session:
            row = session.get(Task, task_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Task không tồn tại.")
            if TaskState(row.state) in TERMINAL_TASK_STATES:
                return TaskDTO.from_row(row)
            row.state = TaskState.SUCCEEDED.value
            row.version += 1
            row.progress = 1.0
            row.error_code = None
            row.error_message = None
            row.updated_at = utcnow()
            if effective:
                row.effective_json = effective
            for asset_id, role, ordinal in outputs or []:
                session.add(TaskOutput(task_id=task_id, asset_id=asset_id, role=role, ordinal=ordinal))
            attempt = session.scalars(
                select(TaskAttempt)
                .where(TaskAttempt.task_id == task_id)
                .order_by(TaskAttempt.attempt_no.desc())
                .limit(1)
            ).first()
            if attempt is not None:
                attempt.state = TaskState.SUCCEEDED.value
                attempt.lease_expires_at = None
            self._promote_ready(session)
            self._refresh_project(session, row.project_id)
            session.flush()
            return TaskDTO.from_row(row)

    def fail(
        self,
        task_id: str,
        code: ErrorCode | str,
        message: str,
        *,
        retryable: bool = False,
        max_attempts: int = 3,
    ) -> TaskDTO:
        code_value = code.value if isinstance(code, ErrorCode) else str(code)
        with self.db.session() as session:
            row = session.get(Task, task_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Task không tồn tại.")
            attempt_count = (
                session.query(TaskAttempt).filter(TaskAttempt.task_id == task_id).count()
            )
            if retryable and attempt_count < max_attempts:
                target = TaskState.RETRY_WAIT
            else:
                target = TaskState.FAILED
            row.state = target.value
            row.version += 1
            row.error_code = code_value
            row.error_message = message
            row.updated_at = utcnow()
            attempt = session.scalars(
                select(TaskAttempt)
                .where(TaskAttempt.task_id == task_id)
                .order_by(TaskAttempt.attempt_no.desc())
                .limit(1)
            ).first()
            if attempt is not None:
                attempt.state = target.value
                attempt.error_code = code_value
                attempt.lease_expires_at = None
            if target == TaskState.FAILED:
                self._block_descendants(session, task_id)
            self._refresh_project(session, row.project_id)
            session.flush()
            return TaskDTO.from_row(row)

    def _block_descendants(self, session: Session, task_id: str) -> None:
        frontier = [task_id]
        seen: set[str] = set()
        while frontier:
            current = frontier.pop()
            for child_id in session.scalars(
                select(TaskDep.task_id).where(TaskDep.prerequisite_id == current)
            ):
                if child_id in seen:
                    continue
                seen.add(child_id)
                child = session.get(Task, child_id)
                if child and child.state in (
                    TaskState.WAITING_DEPENDENCY.value,
                    TaskState.QUEUED.value,
                ):
                    child.state = TaskState.BLOCKED_DEPENDENCY.value
                    child.version += 1
                frontier.append(child_id)

    def _refresh_project(self, session: Session, project_id: str | None) -> None:
        if not project_id:
            return
        project = session.get(Project, project_id)
        if project is None:
            return
        states = list(session.scalars(select(Task.state).where(Task.project_id == project_id)))
        if not states:
            return
        active = any(s in {x.value for x in ACTIVE_TASK_STATES} for s in states)
        queued = any(s in (TaskState.QUEUED.value, TaskState.WAITING_DEPENDENCY.value) for s in states)
        reconcile = any(s == TaskState.RECONCILE_REQUIRED.value for s in states)
        terminal = all(s in {x.value for x in TERMINAL_TASK_STATES} for s in states)
        succeeded = sum(1 for s in states if s == TaskState.SUCCEEDED.value)
        cancelled = sum(1 for s in states if s == TaskState.CANCELLED.value)
        if active:
            project.state = "RUNNING"
        elif reconcile:
            project.state = "NEEDS_REVIEW"
        elif queued:
            project.state = "QUEUED"
        elif terminal:
            if succeeded == len(states):
                project.state = "COMPLETED"
            elif cancelled == len(states):
                project.state = "CANCELLED"
            elif succeeded > 0:
                project.state = "PARTIAL_FAILED"
            else:
                project.state = "FAILED"
        else:
            project.state = "NEEDS_REVIEW"
        project.updated_at = utcnow()

    # -- cancel / retry ------------------------------------------------
    def cancel(self, task_id: str) -> TaskDTO:
        with self.db.session() as session:
            row = session.get(Task, task_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Task không tồn tại.")
            state = TaskState(row.state)
            if state in TERMINAL_TASK_STATES:
                return TaskDTO.from_row(row)
            if state in ACTIVE_TASK_STATES:
                row.state = TaskState.CANCEL_REQUESTED.value
            else:
                row.state = TaskState.CANCELLED.value
            row.version += 1
            row.updated_at = utcnow()
            for descendant in self._descendants_in_session(session, task_id):
                child = session.get(Task, descendant)
                if child and child.state not in {s.value for s in TERMINAL_TASK_STATES}:
                    child.state = TaskState.CANCELLED.value
                    child.version += 1
            self._refresh_project(session, row.project_id)
            session.flush()
            return TaskDTO.from_row(row)

    @staticmethod
    def _descendants_in_session(session: Session, task_id: str) -> set[str]:
        found: set[str] = set()
        frontier = [task_id]
        while frontier:
            current = frontier.pop()
            for child in session.scalars(
                select(TaskDep.task_id).where(TaskDep.prerequisite_id == current)
            ):
                if child not in found:
                    found.add(child)
                    frontier.append(child)
        return found

    def retry(self, task_id: str) -> TaskDTO:
        with self.db.session() as session:
            row = session.get(Task, task_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Task không tồn tại.")
            state = TaskState(row.state)
            if state not in (TaskState.FAILED, TaskState.BLOCKED_DEPENDENCY, TaskState.RETRY_WAIT):
                raise StudioError(
                    code=ErrorCode.STATE_CONFLICT,
                    message_vi=f"Chỉ retry task lỗi/bị chặn, hiện tại là {state.value}.",
                )
            dep_ids = list(
                session.scalars(select(TaskDep.prerequisite_id).where(TaskDep.task_id == task_id))
            )
            dep_rows = (
                list(session.scalars(select(Task).where(Task.id.in_(dep_ids)))) if dep_ids else []
            )
            if any(d.state == TaskState.FAILED.value for d in dep_rows):
                raise err(
                    ErrorCode.DEPENDENCY_FAILED,
                    "Task phụ thuộc vẫn lỗi; hãy retry task phụ thuộc trước.",
                )
            row.state = (
                TaskState.QUEUED.value
                if all(d.state == TaskState.SUCCEEDED.value for d in dep_rows)
                else TaskState.WAITING_DEPENDENCY.value
            )
            row.error_code = None
            row.error_message = None
            row.version += 1
            row.updated_at = utcnow()
            session.flush()
            return TaskDTO.from_row(row)

    def resume_external(self, task_id: str) -> TaskDTO:
        with self.db.session() as session:
            row = session.get(Task, task_id)
            if row is None or TaskState(row.state) != TaskState.WAITING_EXTERNAL:
                raise err(ErrorCode.STATE_CONFLICT, "Task không ở trạng thái chờ thao tác ngoài.")
            row.state = TaskState.QUEUED.value
            row.version += 1
            session.flush()
            return TaskDTO.from_row(row)

    # -- recovery ------------------------------------------------------
    def recover_on_startup(self, *, stale_after_seconds: int = 120) -> dict:
        """Never resubmit blindly: expired leases become RECONCILE_REQUIRED."""
        report = {"reconciled": 0, "cancelled": 0, "promoted": 0}
        cutoff = utcnow() - timedelta(seconds=stale_after_seconds)
        with self.db.session() as session:
            for row in session.scalars(select(Task)):
                state = TaskState(row.state)
                updated = row.updated_at
                if updated is not None and updated.tzinfo is None:
                    updated = updated.replace(tzinfo=timezone.utc)
                if state in ACTIVE_TASK_STATES and updated is not None and updated < cutoff:
                    attempt = session.scalars(
                        select(TaskAttempt)
                        .where(TaskAttempt.task_id == row.id)
                        .order_by(TaskAttempt.attempt_no.desc())
                        .limit(1)
                    ).first()
                    row.state = TaskState.RECONCILE_REQUIRED.value
                    row.version += 1
                    if attempt is not None and attempt.external_id:
                        attempt.state = TaskState.RECONCILE_REQUIRED.value
                    report["reconciled"] += 1
                elif state == TaskState.CANCEL_REQUESTED:
                    row.state = TaskState.CANCELLED.value
                    row.version += 1
                    report["cancelled"] += 1
            before = session.query(Task).filter(
                Task.state == TaskState.WAITING_DEPENDENCY.value
            ).count()
            self._promote_ready(session)
            after = session.query(Task).filter(
                Task.state.in_([TaskState.QUEUED.value, TaskState.BLOCKED_DEPENDENCY.value])
            ).count()
            report["promoted"] = max(0, after - before)
        return report
