"""SQLAlchemy ORM models (V3 schema).

The V3 ``tasks`` tables are the canonical scheduler. The baseline ``jobs`` /
``attempts`` / ``outputs`` scheduler tables are intentionally not created to
avoid two schedulers; every baseline job concept maps to a task:
  jobs -> tasks, attempts -> task_attempts, outputs -> task_outputs,
  job_events -> task_attempts.state history + task state updates.
Other baseline tables (assets, provider_profiles, batches, assemblies,
audio_rights, presets, app_settings) are retained.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column("bytes", Integer, nullable=False, default=0)
    mime: Mapped[str] = mapped_column(String(128), nullable=False, default="application/octet-stream")
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="user_import")
    origin_meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    rights: Mapped[list["AssetRights"]] = relationship(
        back_populates="asset", foreign_keys="AssetRights.asset_id"
    )


class ProviderProfile(Base):
    __tablename__ = "provider_profiles"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    workflow_hash: Mapped[str | None] = mapped_column(String(64))
    model_revision: Mapped[str | None] = mapped_column(String(128))
    capabilities_json: Mapped[dict] = mapped_column(JSON, default=dict)
    license_ref: Mapped[str | None] = mapped_column(String(512))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime)


class Batch(Base, TimestampMixin):
    __tablename__ = "batches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="batch")
    defaults_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    input_json: Mapped[dict] = mapped_column(JSON, default=dict)
    target_duration_ms: Mapped[int | None] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)

    scenes: Mapped[list["Scene"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Scene.ordinal"
    )


class Scene(Base):
    __tablename__ = "scenes"
    __table_args__ = (UniqueConstraint("project_id", "ordinal", name="uq_scene_project_ordinal"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    input_json: Mapped[dict] = mapped_column(JSON, default=dict)
    effective_json: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)

    project: Mapped[Project] = relationship(back_populates="scenes")


class SceneAsset(Base):
    __tablename__ = "scene_assets"
    __table_args__ = (
        UniqueConstraint("scene_id", "revision", "role", "position", name="uq_scene_asset_role"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scene_id: Mapped[str] = mapped_column(ForeignKey("scenes.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), nullable=False)


class Task(Base, TimestampMixin):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_task_state_created", "state", "created_at"),
        Index("ix_task_project", "project_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True
    )
    scene_id: Mapped[str | None] = mapped_column(ForeignKey("scenes.id", ondelete="CASCADE"))
    scene_revision: Mapped[int | None] = mapped_column(Integer)
    batch_id: Mapped[str | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    request_json: Mapped[dict] = mapped_column(JSON, default=dict)
    effective_json: Mapped[dict] = mapped_column(JSON, default=dict)
    cache_key: Mapped[str | None] = mapped_column(String(64), index=True)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    progress: Mapped[float | None] = mapped_column(Float)
    stage: Mapped[str | None] = mapped_column(String(255))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)


class TaskDep(Base):
    __tablename__ = "task_deps"
    __table_args__ = (UniqueConstraint("task_id", "prerequisite_id", name="uq_task_dep"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    prerequisite_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )


class TaskAttempt(Base, TimestampMixin):
    __tablename__ = "task_attempts"
    __table_args__ = (UniqueConstraint("task_id", "attempt_no", name="uq_task_attempt"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255), index=True)
    lease_owner: Mapped[str | None] = mapped_column(String(255))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime)
    submission_intent: Mapped[dict | None] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="QUEUED")
    error_code: Mapped[str | None] = mapped_column(String(64))
    result_meta_redacted: Mapped[dict] = mapped_column(JSON, default=dict)


class TaskOutput(Base):
    __tablename__ = "task_outputs"
    __table_args__ = (UniqueConstraint("task_id", "role", "ordinal", name="uq_task_output"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="primary")
    ordinal: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Handoff(Base):
    __tablename__ = "handoffs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), unique=True)
    package_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="google_flow")
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    imported_asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)


class VoiceProfile(Base):
    __tablename__ = "voice_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    engine_profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    preset_id: Mapped[str | None] = mapped_column(String(128))
    reference_asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"))
    transcript: Mapped[str | None] = mapped_column(Text)
    consent_id: Mapped[str | None] = mapped_column(ForeignKey("voice_consents.id"))
    state: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    checksum: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class VoiceConsent(Base):
    __tablename__ = "voice_consents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scope: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_label: Mapped[str | None] = mapped_column(String(255))
    attested_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allowed_use: Mapped[str] = mapped_column(Text, default="")
    evidence_asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"))
    granted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    retention_days: Mapped[int | None] = mapped_column(Integer)


class AssetRights(Base):
    __tablename__ = "asset_rights"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    intended_use: Mapped[str] = mapped_column(String(255), nullable=False, default="general")
    source_url: Mapped[str | None] = mapped_column(String(1024))
    license_ref: Mapped[str | None] = mapped_column(String(512))
    evidence_asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"))
    status: Mapped[str] = mapped_column(String(32), default="UNVERIFIED", nullable=False)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    reviewer: Mapped[str | None] = mapped_column(String(255))
    attribution: Mapped[str | None] = mapped_column(Text)

    asset: Mapped[Asset] = relationship(
        back_populates="rights", foreign_keys=[asset_id]
    )


class ExportRecord(Base):
    __tablename__ = "export_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    project_revision: Mapped[int | None] = mapped_column(Integer)
    final_asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"))
    no_music_asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"))
    srt_asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"))
    manifest_path: Mapped[str | None] = mapped_column(String(1024))
    rights_state: Mapped[str] = mapped_column(String(32), default="UNVERIFIED")
    qa_state: Mapped[str] = mapped_column(String(32), default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class Assembly(Base, TimestampMixin):
    __tablename__ = "assemblies"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    output_config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)


class AssemblyItem(Base):
    __tablename__ = "assembly_items"
    __table_args__ = (UniqueConstraint("assembly_id", "position", name="uq_assembly_position"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    assembly_id: Mapped[str] = mapped_column(
        ForeignKey("assemblies.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    video_asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), nullable=False)
    in_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    out_ms: Mapped[int | None] = mapped_column(Integer)


class AudioRights(Base):
    __tablename__ = "audio_rights"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    source_url: Mapped[str | None] = mapped_column(String(1024))
    title: Mapped[str | None] = mapped_column(String(255))
    artist: Mapped[str | None] = mapped_column(String(255))
    license_type: Mapped[str | None] = mapped_column(String(255))
    evidence_asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"))
    attribution: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="UNVERIFIED", nullable=False)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    reviewer: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)


class Preset(Base, TimestampMixin):
    __tablename__ = "presets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    value_json: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
