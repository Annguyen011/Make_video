"""Application bootstrap."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from ..application.services import build_services
from ..config import AppConfig
from ..infrastructure.db.migrations import upgrade_database
from ..infrastructure.db.repositories import get_setting
from ..infrastructure.db.session import Database
from ..infrastructure.logging import setup_logging
from ..infrastructure.storage.paths import WorkspaceLayout
from .design_system import apply_theme
from .context import AppContext
from .main_window import MainWindow


def build_context(config: AppConfig) -> AppContext:
    layout = WorkspaceLayout(config.workspace_dir).ensure()
    setup_logging(layout.root / "logs")
    upgrade_database(config)
    db = Database(config.db_path)
    services = build_services(config, layout, db)
    with db.session() as session:
        saved_url = get_setting(session, "comfyui_url", None)
    if saved_url and saved_url != config.comfyui_url and services.reload_engine:
        try:
            services.reload_engine(str(saved_url))
        except Exception:  # noqa: BLE001 - bad saved URL must not crash startup
            pass
    services.worker.start()
    return AppContext(config=config, layout=layout, db=db, services=services)


def run_app(config: AppConfig | None = None) -> int:
    config = config or AppConfig.from_env()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Free AI Video Studio")
    app.setApplicationDisplayName("Free AI Video Studio")
    ctx = build_context(config)
    with ctx.db.session() as session:
        theme = str(get_setting(session, "theme", "dark"))
    apply_theme(app, theme)
    ctx.extras["apply_theme"] = lambda selected: apply_theme(app, selected)
    window = MainWindow(ctx)
    window.show()
    return app.exec()
