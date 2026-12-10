"""Shared UI dependencies passed to every page."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import AppConfig
from ..infrastructure.db.session import Database
from ..infrastructure.storage.paths import WorkspaceLayout


@dataclass
class AppContext:
    config: AppConfig
    layout: WorkspaceLayout
    db: Database
    services: object | None = None
    env: object | None = None
    extras: dict = field(default_factory=dict)
