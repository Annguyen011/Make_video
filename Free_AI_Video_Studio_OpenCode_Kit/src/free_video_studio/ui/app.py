"""Application bootstrap."""

from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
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
        saved_voicebox = get_setting(session, "voicebox_url", None)
    if saved_url and saved_url != config.comfyui_url and services.reload_engine:
        try:
            services.reload_engine(str(saved_url))
        except Exception:  # noqa: BLE001 - bad saved URL must not crash startup
            pass
    if saved_voicebox and str(saved_voicebox) != (config.voicebox_url or "") and getattr(services, "reload_speech", None):
        try:
            services.reload_speech(str(saved_voicebox))
        except Exception:
            pass
    services.worker.start()
    ctx = AppContext(config=config, layout=layout, db=db, services=services)

    def _reload_speech() -> None:
        with db.session() as session:
            url = str(get_setting(session, "voicebox_url", config.voicebox_url))
        if getattr(services, "reload_speech", None):
            services.reload_speech(url)
    ctx.extras["reload_speech"] = _reload_speech
    # Expose the centralized Voicebox service to all pages.
    ctx.extras["voicebox_service"] = services.voicebox
    # Backward-compat key used by tests and older code paths.
    ctx.extras["voicebox_manager"] = services.voicebox.manager
    return ctx


def run_app(config: AppConfig | None = None) -> int:
    config = config or AppConfig.from_env()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Free AI Video Studio")
    app.setApplicationDisplayName("Free AI Video Studio")
    ctx = build_context(config)
    with ctx.db.session() as session:
        theme = str(get_setting(session, "theme", "dark"))
    ctx.extras["theme"] = theme
    apply_theme(app, theme)
    window = MainWindow(ctx)
    ctx.extras["apply_theme"] = window._apply_theme
    window.show()

    # Auto-start Voicebox after the UI is visible (non-blocking).
    def _start_voicebox() -> None:
        vb = ctx.extras.get("voicebox_service")
        if vb is not None:
            vb.auto_start()

    QTimer.singleShot(0, _start_voicebox)
    return app.exec()
