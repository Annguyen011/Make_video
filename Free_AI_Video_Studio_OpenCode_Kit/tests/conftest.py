from __future__ import annotations

import os
from pathlib import Path

import pytest

from free_video_studio.config import AppConfig
from free_video_studio.infrastructure.db.migrations import upgrade_database
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout


@pytest.fixture(autouse=True)
def _offscreen(monkeypatch: pytest.MonkeyPatch) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture()
def config(tmp_path: Path) -> AppConfig:
    return AppConfig(workspace_dir=tmp_path / "workspace")


@pytest.fixture()
def layout(config: AppConfig) -> WorkspaceLayout:
    return WorkspaceLayout(config.workspace_dir).ensure()


@pytest.fixture()
def migrated_config(config: AppConfig) -> AppConfig:
    upgrade_database(config)
    return config


@pytest.fixture()
def db(migrated_config: AppConfig) -> Database:
    database = Database(migrated_config.db_path)
    yield database
    database.dispose()


@pytest.fixture()
def fast_config(migrated_config: AppConfig) -> AppConfig:
    from dataclasses import replace

    return replace(
        migrated_config,
        poll_initial_seconds=0.01,
        poll_max_seconds=0.02,
        lease_seconds=5,
    )


@pytest.fixture()
def services(fast_config: AppConfig, db: Database):
    from free_video_studio.application.services import build_services

    layout = WorkspaceLayout(fast_config.workspace_dir).ensure()
    return build_services(fast_config, layout, db)
