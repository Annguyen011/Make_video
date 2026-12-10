"""Typed application errors.

Every error carries a stable machine code, a Vietnamese human message, a next
action and whether retrying is safe. Raw provider payloads are never stored in
``message`` (they are redacted before logging or persistence).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ErrorCode(str, Enum):
    # Baseline taxonomy
    INVALID_PROMPT = "INVALID_PROMPT"
    IMAGE_REQUIRED = "IMAGE_REQUIRED"
    IMAGE_INVALID = "IMAGE_INVALID"
    UNSUPPORTED_SETTING = "UNSUPPORTED_SETTING"
    PROVIDER_UNREACHABLE = "PROVIDER_UNREACHABLE"
    MODEL_MISSING = "MODEL_MISSING"
    NODE_MISSING = "NODE_MISSING"
    WORKFLOW_INVALID = "WORKFLOW_INVALID"
    HARDWARE_UNSUPPORTED = "HARDWARE_UNSUPPORTED"
    GPU_OOM = "GPU_OOM"
    DISK_FULL = "DISK_FULL"
    LICENSE_UNKNOWN = "LICENSE_UNKNOWN"
    REMOTE_CONSENT_REQUIRED = "REMOTE_CONSENT_REQUIRED"
    FREE_QUOTA_EXHAUSTED = "FREE_QUOTA_EXHAUSTED"
    COST_UNKNOWN = "COST_UNKNOWN"
    PAID_BLOCKED = "PAID_BLOCKED"
    RATE_LIMIT = "RATE_LIMIT"
    NETWORK_TRANSIENT = "NETWORK_TRANSIENT"
    SUBMISSION_UNKNOWN = "SUBMISSION_UNKNOWN"
    GENERATION_FAILED = "GENERATION_FAILED"
    PROVIDER_OUTPUT_MISSING = "PROVIDER_OUTPUT_MISSING"
    MEDIA_INVALID = "MEDIA_INVALID"
    FFMPEG_NOT_FOUND = "FFMPEG_NOT_FOUND"
    RENDER_FAILED = "RENDER_FAILED"
    AUDIO_RIGHTS_UNVERIFIED = "AUDIO_RIGHTS_UNVERIFIED"
    CANCEL_UNSUPPORTED = "CANCEL_UNSUPPORTED"
    FILE_MISSING = "FILE_MISSING"
    HASH_MISMATCH = "HASH_MISMATCH"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    DB_LOCKED = "DB_LOCKED"
    # V3 additions
    NO_IMAGE_ENGINE = "NO_IMAGE_ENGINE"
    NO_VIDEO_ENGINE = "NO_VIDEO_ENGINE"
    NO_SPEECH_ENGINE = "NO_SPEECH_ENGINE"
    UNSUPPORTED_MODE = "UNSUPPORTED_MODE"
    INCOMPATIBLE_ROLE = "INCOMPATIBLE_ROLE"
    MODEL_LICENSE_UNVERIFIED = "MODEL_LICENSE_UNVERIFIED"
    FREE_CAP_UNKNOWN = "FREE_CAP_UNKNOWN"
    CLOUD_UPLOAD_NOT_APPROVED = "CLOUD_UPLOAD_NOT_APPROVED"
    FLOW_WAITING_USER = "FLOW_WAITING_USER"
    FLOW_IMPORT_INVALID = "FLOW_IMPORT_INVALID"
    VOICE_CONSENT_REQUIRED = "VOICE_CONSENT_REQUIRED"
    VOICE_CONSENT_REVOKED = "VOICE_CONSENT_REVOKED"
    VOICE_SAMPLE_INVALID = "VOICE_SAMPLE_INVALID"
    VOICE_MODEL_UNAVAILABLE = "VOICE_MODEL_UNAVAILABLE"
    SPEECH_TOO_LONG = "SPEECH_TOO_LONG"
    DEPENDENCY_FAILED = "DEPENDENCY_FAILED"
    CYCLE_DETECTED = "CYCLE_DETECTED"
    SUBTITLE_ALIGNMENT_FAILED = "SUBTITLE_ALIGNMENT_FAILED"
    RIGHTS_BLOCKED = "RIGHTS_BLOCKED"
    NATIVE_EXTENSION_UNAVAILABLE = "NATIVE_EXTENSION_UNAVAILABLE"
    # Internal safety
    PATH_UNSAFE = "PATH_UNSAFE"
    INVALID_INPUT = "INVALID_INPUT"
    NOT_FOUND = "NOT_FOUND"
    STATE_CONFLICT = "STATE_CONFLICT"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    UNSUPPORTED = "UNSUPPORTED"


_RETRYABLE = frozenset(
    {
        ErrorCode.RATE_LIMIT,
        ErrorCode.NETWORK_TRANSIENT,
        ErrorCode.DB_LOCKED,
    }
)


@dataclass
class StudioError(Exception):
    code: ErrorCode
    message_vi: str
    next_action: str = ""
    retryable: bool = False
    details: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.retryable and self.code in _RETRYABLE:
            self.retryable = True
        Exception.__init__(self, f"{self.code.value}: {self.message_vi}")

    def to_dict(self) -> dict:
        return {
            "code": self.code.value,
            "message": self.message_vi,
            "next_action": self.next_action,
            "retryable": self.retryable,
        }


def err(code: ErrorCode, message_vi: str, next_action: str = "", retryable: bool = False) -> StudioError:
    return StudioError(code=code, message_vi=message_vi, next_action=next_action, retryable=retryable)
