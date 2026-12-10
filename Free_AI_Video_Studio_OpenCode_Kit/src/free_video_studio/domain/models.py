"""Core enums and state sets shared by every layer.

The names are the canonical machine values persisted in SQLite. UI labels are
Vietnamese and live in the UI layer, never in the database.
"""

from __future__ import annotations

from enum import Enum


class StrEnum(str, Enum):
    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value


class VisualMode(StrEnum):
    T2I = "t2i"
    T2V = "t2v"
    I2V = "i2v"
    AUTO_I2V = "auto_i2v"
    V2V = "v2v"
    MOTION_TRANSFER = "motion_transfer"
    REFERENCE_TO_VIDEO = "reference_to_video"
    FIRST_LAST = "first_last"
    EXTEND = "extend"


class SpeechMode(StrEnum):
    TTS = "tts"
    CLONE_TTS = "clone_tts"


class AudioMode(StrEnum):
    NONE = "none"
    PRESET = "preset"
    CLONE = "clone"
    IMPORTED = "imported"


class ProjectMode(StrEnum):
    CLIP = "clip"
    PROJECT = "project"
    BATCH = "batch"


class TaskKind(StrEnum):
    PLAN = "PLAN"
    IMAGE_GEN = "IMAGE_GEN"
    IMAGE_REVIEW = "IMAGE_REVIEW"
    VIDEO_PREP = "VIDEO_PREP"
    VIDEO_GEN = "VIDEO_GEN"
    FLOW_HANDOFF = "FLOW_HANDOFF"
    TTS = "TTS"
    SUBTITLE = "SUBTITLE"
    COMPOSE = "COMPOSE"
    QA = "QA"
    EXPORT = "EXPORT"


class TaskState(StrEnum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    VALIDATING = "VALIDATING"
    PREPARING = "PREPARING"
    SUBMITTING = "SUBMITTING"
    GENERATING = "GENERATING"
    DOWNLOADING = "DOWNLOADING"
    VERIFYING = "VERIFYING"
    POSTPROCESSING = "POSTPROCESSING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    CANCEL_REQUESTED = "CANCEL_REQUESTED"
    RETRY_WAIT = "RETRY_WAIT"
    WAITING_DEPENDENCY = "WAITING_DEPENDENCY"
    WAITING_EXTERNAL = "WAITING_EXTERNAL"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    BLOCKED_DEPENDENCY = "BLOCKED_DEPENDENCY"
    RECONCILE_REQUIRED = "RECONCILE_REQUIRED"


TERMINAL_TASK_STATES = frozenset({TaskState.SUCCEEDED, TaskState.FAILED, TaskState.CANCELLED})
ACTIVE_TASK_STATES = frozenset(
    {
        TaskState.VALIDATING,
        TaskState.PREPARING,
        TaskState.SUBMITTING,
        TaskState.GENERATING,
        TaskState.DOWNLOADING,
        TaskState.VERIFYING,
        TaskState.POSTPROCESSING,
    }
)
WAIT_TASK_STATES = frozenset(
    {
        TaskState.WAITING_DEPENDENCY,
        TaskState.WAITING_EXTERNAL,
        TaskState.WAITING_APPROVAL,
        TaskState.BLOCKED_DEPENDENCY,
        TaskState.RECONCILE_REQUIRED,
        TaskState.RETRY_WAIT,
    }
)

# Allowed forward transitions. Any transition not listed is a programming error.
TASK_TRANSITIONS: dict[TaskState, frozenset[TaskState]] = {
    TaskState.PENDING: frozenset({TaskState.QUEUED, TaskState.WAITING_DEPENDENCY, TaskState.CANCELLED}),
    TaskState.WAITING_DEPENDENCY: frozenset(
        {TaskState.QUEUED, TaskState.BLOCKED_DEPENDENCY, TaskState.CANCELLED}
    ),
    TaskState.QUEUED: frozenset(
        {TaskState.VALIDATING, TaskState.CANCEL_REQUESTED, TaskState.CANCELLED}
    ),
    TaskState.VALIDATING: frozenset(
        {TaskState.PREPARING, TaskState.FAILED, TaskState.CANCEL_REQUESTED}
    ),
    TaskState.PREPARING: frozenset(
        {
            TaskState.SUBMITTING,
            TaskState.POSTPROCESSING,
            TaskState.WAITING_APPROVAL,
            TaskState.FAILED,
            TaskState.CANCEL_REQUESTED,
        }
    ),
    TaskState.SUBMITTING: frozenset(
        {
            TaskState.GENERATING,
            TaskState.FAILED,
            TaskState.RECONCILE_REQUIRED,
            TaskState.CANCEL_REQUESTED,
            TaskState.WAITING_EXTERNAL,
        }
    ),
    TaskState.GENERATING: frozenset(
        {
            TaskState.DOWNLOADING,
            TaskState.POSTPROCESSING,
            TaskState.FAILED,
            TaskState.RECONCILE_REQUIRED,
            TaskState.CANCEL_REQUESTED,
            TaskState.WAITING_EXTERNAL,
        }
    ),
    TaskState.DOWNLOADING: frozenset(
        {
            TaskState.VERIFYING,
            TaskState.FAILED,
            TaskState.RETRY_WAIT,
            TaskState.CANCEL_REQUESTED,
            TaskState.RECONCILE_REQUIRED,
        }
    ),
    TaskState.VERIFYING: frozenset(
        {TaskState.POSTPROCESSING, TaskState.FAILED, TaskState.RETRY_WAIT, TaskState.CANCEL_REQUESTED}
    ),
    TaskState.POSTPROCESSING: frozenset(
        {TaskState.SUCCEEDED, TaskState.FAILED, TaskState.CANCEL_REQUESTED}
    ),
    TaskState.RETRY_WAIT: frozenset({TaskState.QUEUED, TaskState.CANCELLED, TaskState.FAILED}),
    TaskState.CANCEL_REQUESTED: frozenset({TaskState.CANCELLED, TaskState.FAILED}),
    TaskState.WAITING_EXTERNAL: frozenset(
        {TaskState.QUEUED, TaskState.CANCELLED, TaskState.WAITING_APPROVAL}
    ),
    TaskState.WAITING_APPROVAL: frozenset({TaskState.QUEUED, TaskState.CANCELLED}),
    TaskState.RECONCILE_REQUIRED: frozenset(
        {TaskState.QUEUED, TaskState.FAILED, TaskState.CANCELLED}
    ),
    TaskState.BLOCKED_DEPENDENCY: frozenset({TaskState.QUEUED, TaskState.CANCELLED}),
    TaskState.SUCCEEDED: frozenset(),
    TaskState.FAILED: frozenset({TaskState.RETRY_WAIT, TaskState.QUEUED}),
    TaskState.CANCELLED: frozenset(),
}


class AssetKind(StrEnum):
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    SUBTITLE = "subtitle"
    CONTROL = "control"
    MANIFEST = "manifest"
    EVIDENCE = "evidence"


class SourceType(StrEnum):
    AI_GENERATED = "ai_generated"
    EXTERNAL_MANUAL = "external_manual"
    USER_IMPORT = "user_import"
    TEST_FIXTURE = "test_fixture"


class AssetRole(StrEnum):
    START_IMAGE = "start_image"
    END_IMAGE = "end_image"
    SUBJECT_IMAGE = "subject_image"
    SOURCE_VIDEO = "source_video"
    MOTION_VIDEO = "motion_video"
    REFERENCE_IMAGE = "reference_image"
    MASK = "mask"
    NARRATION = "narration"
    MUSIC = "music"
    SFX = "sfx"


REQUIRED_ROLES: dict[VisualMode, tuple[AssetRole, ...]] = {
    VisualMode.T2I: (),
    VisualMode.T2V: (),
    VisualMode.I2V: (AssetRole.START_IMAGE,),
    VisualMode.AUTO_I2V: (),
    VisualMode.V2V: (AssetRole.SOURCE_VIDEO,),
    VisualMode.MOTION_TRANSFER: (AssetRole.SUBJECT_IMAGE, AssetRole.MOTION_VIDEO),
    VisualMode.REFERENCE_TO_VIDEO: (AssetRole.REFERENCE_IMAGE,),
    VisualMode.FIRST_LAST: (AssetRole.START_IMAGE, AssetRole.END_IMAGE),
    VisualMode.EXTEND: (AssetRole.SOURCE_VIDEO,),
}

VIDEO_MODES = frozenset(
    {
        VisualMode.T2V,
        VisualMode.I2V,
        VisualMode.AUTO_I2V,
        VisualMode.V2V,
        VisualMode.MOTION_TRANSFER,
        VisualMode.REFERENCE_TO_VIDEO,
        VisualMode.FIRST_LAST,
        VisualMode.EXTEND,
    }
)


class ProviderHealth(StrEnum):
    READY = "ready"
    MISSING = "missing"
    UNREACHABLE = "unreachable"
    UNSUPPORTED = "unsupported"
    UNVERIFIED = "unverified"
    DISABLED = "disabled"


class Pricing(StrEnum):
    LOCAL_NO_API_FEE = "local_no_api_fee"
    VERIFIED_FREE_CAP = "verified_free_cap"
    PAID = "paid"
    UNKNOWN = "unknown"


class DataLocation(StrEnum):
    LOCAL = "local"
    USER_MANAGED_REMOTE = "user_managed_remote"
    THIRD_PARTY = "third_party"


class RightsStatus(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class VoiceProfileKind(StrEnum):
    PRESET = "preset"
    CLONE = "clone"


class VoiceProfileState(StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REVOKED = "revoked"


class ProjectState(StrEnum):
    DRAFT = "DRAFT"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    PARTIAL_FAILED = "PARTIAL_FAILED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class BatchState(StrEnum):
    DRAFT = "DRAFT"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    PARTIAL_FAILED = "PARTIAL_FAILED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


ASPECT_RATIOS = ("9:16", "16:9", "1:1")
EXPORT_PRESETS: dict[str, tuple[int, int]] = {
    "shorts1080": (1080, 1920),
    "landscape1080": (1920, 1080),
    "square1080": (1080, 1080),
}


def required_roles(mode: VisualMode) -> tuple[AssetRole, ...]:
    return REQUIRED_ROLES[mode]
