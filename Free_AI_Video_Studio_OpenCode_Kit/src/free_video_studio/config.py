"""Application configuration.

Values come from environment variables with the safe V3 defaults. FREE_ONLY is
not user-toggleable: loading a config that tries to disable it raises.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from .domain.errors import ErrorCode, StudioError

_ENV_PREFIX = "FREE_VIDEO_STUDIO_"


def _bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _default_workspace() -> Path:
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / "free-ai-video-studio"
    return Path.home() / ".local" / "share" / "free-ai-video-studio"


@dataclass(frozen=True)
class AppConfig:
    free_only: bool = True
    allow_paid: bool = False
    allow_remote_upload: bool = False
    comfyui_url: str = "http://127.0.0.1:8188"
    max_batch_size: int = 30
    gpu_concurrency: int = 1
    max_image_mib: int = 25
    max_image_pixels: int = 40_000_000
    max_download_mib: int = 1024
    default_aspect_ratio: str = "9:16"
    default_preset: str = "draft"
    default_export_preset: str = "shorts1080"
    default_audio_mode: str = "none"
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    vieneu_command: str | None = None
    vieneu_mode: str = "v3turbo"
    voicebox_url: str = "http://127.0.0.1:17493"
    local_llm_command: str | None = None
    workspace_dir: Path = field(default_factory=_default_workspace)
    min_free_disk_gib: int = 5
    job_timeout_seconds: int = 1800
    poll_initial_seconds: float = 2.0
    poll_max_seconds: float = 10.0
    lease_seconds: int = 60
    heartbeat_seconds: int = 15

    def __post_init__(self) -> None:
        if not self.free_only or self.allow_paid:
            raise StudioError(
                code=ErrorCode.PAID_BLOCKED,
                message_vi="FREE_ONLY là ràng buộc cố định của V3; không thể tắt.",
                next_action="Xóa FREE_ONLY=false/ALLOW_PAID=true khỏi cấu hình.",
            )
        if self.max_batch_size < 1:
            raise StudioError(
                code=ErrorCode.INVALID_INPUT,
                message_vi="MAX_BATCH_SIZE phải >= 1.",
            )

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "AppConfig":
        env = dict(os.environ if env is None else env)
        kw: dict = {}
        mapping = {
            "COMFYUI_URL": ("comfyui_url", str),
            "MAX_BATCH_SIZE": ("max_batch_size", int),
            "GPU_CONCURRENCY": ("gpu_concurrency", int),
            "MAX_IMAGE_MIB": ("max_image_mib", int),
            "MAX_IMAGE_PIXELS": ("max_image_pixels", int),
            "MAX_DOWNLOAD_MIB": ("max_download_mib", int),
            "DEFAULT_ASPECT_RATIO": ("default_aspect_ratio", str),
            "DEFAULT_PRESET": ("default_preset", str),
            "DEFAULT_EXPORT_PRESET": ("default_export_preset", str),
            "DEFAULT_AUDIO_MODE": ("default_audio_mode", str),
            "FFMPEG_PATH": ("ffmpeg_path", str),
            "FFPROBE_PATH": ("ffprobe_path", str),
            "VIENEU_COMMAND": ("vieneu_command", str),
            "VIENEU_MODE": ("vieneu_mode", str),
            "VOICEBOX_URL": ("voicebox_url", str),
            "LOCAL_LLM_COMMAND": ("local_llm_command", str),
        }
        for key, (attr, caster) in mapping.items():
            if key in env and env[key] != "":
                kw[attr] = caster(env[key])
        if env.get("FREE_ONLY", "true") != "":
            kw["free_only"] = _bool(env.get("FREE_ONLY", "true"))
        if "ALLOW_PAID" in env:
            kw["allow_paid"] = _bool(env["ALLOW_PAID"])
        if "ALLOW_REMOTE_UPLOAD" in env:
            kw["allow_remote_upload"] = _bool(env["ALLOW_REMOTE_UPLOAD"])
        ws = env.get("FREE_VIDEO_STUDIO_WORKSPACE")
        if ws:
            kw["workspace_dir"] = Path(ws).expanduser()
        return cls(**kw)

    def with_workspace(self, path: Path | str) -> "AppConfig":
        return replace(self, workspace_dir=Path(path))

    @property
    def db_path(self) -> Path:
        return self.workspace_dir / "studio.sqlite3"

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.db_path}"
