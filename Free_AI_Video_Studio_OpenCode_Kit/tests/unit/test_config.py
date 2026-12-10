from __future__ import annotations

from pathlib import Path

import pytest

from free_video_studio.config import AppConfig
from free_video_studio.domain.errors import ErrorCode, StudioError


def test_defaults_are_free_only_and_safe() -> None:
    cfg = AppConfig()
    assert cfg.free_only is True
    assert cfg.allow_paid is False
    assert cfg.allow_remote_upload is False
    assert cfg.max_batch_size == 30
    assert cfg.default_aspect_ratio == "9:16"


def test_env_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cfg = AppConfig.from_env(
        {
            "COMFYUI_URL": "http://127.0.0.1:9000",
            "MAX_BATCH_SIZE": "12",
            "FREE_VIDEO_STUDIO_WORKSPACE": str(tmp_path),
        }
    )
    assert cfg.comfyui_url == "http://127.0.0.1:9000"
    assert cfg.max_batch_size == 12
    assert cfg.workspace_dir == tmp_path


def test_paid_cannot_be_enabled() -> None:
    with pytest.raises(StudioError) as exc:
        AppConfig(allow_paid=True)
    assert exc.value.code == ErrorCode.PAID_BLOCKED


def test_free_only_cannot_be_disabled() -> None:
    with pytest.raises(StudioError):
        AppConfig(free_only=False)
