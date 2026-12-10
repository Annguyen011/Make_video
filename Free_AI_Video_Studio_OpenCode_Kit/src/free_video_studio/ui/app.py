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
from .context import AppContext
from .main_window import MainWindow

STYLESHEET = """
* { font-family: "Noto Sans", "Inter", "Segoe UI", sans-serif; }
QMainWindow, QWidget { background: #14161b; color: #e7e9ee; font-size: 13px; }
QToolTip { background: #1f2430; color: #e7e9ee; border: 1px solid #3a4152; padding: 4px; }
#sidebar {
  background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #10131a, stop:1 #0d1016);
  border: none; border-right: 1px solid #232834; padding: 10px 8px; outline: 0;
}
#sidebar::item { padding: 10px 12px; border-radius: 8px; margin: 2px 4px; color: #cfd5df; }
#sidebar::item:hover { background: #1b2130; color: #ffffff; }
#sidebar::item:selected { background: #2f6feb; color: white; font-weight: 600; }
#pageTitle { font-size: 24px; font-weight: 700; color: #f3f5f8; margin: 2px 0 6px 0; }
#sectionTitle { font-size: 15px; font-weight: 600; margin-top: 8px; color: #f3f5f8; }
QLabel#muted { color: #98a2b3; }
QLabel#hint { color: #9fb3d9; background: #182235; border: 1px solid #29406a; border-radius: 8px; padding: 10px; }
QFrame#guideCard {
  background: #17243a; border: 1px solid #31527f; border-radius: 10px;
}
QLabel#guideTitle { color: #8db7ff; font-size: 14px; font-weight: 700; }
QLabel#guideText { color: #dce8fb; }
QPushButton {
  background: #2f6feb; color: white; border: none; padding: 8px 16px;
  border-radius: 8px; font-weight: 600;
}
QPushButton:hover { background: #3a7bfd; }
QPushButton:pressed { background: #245ec7; }
QPushButton:disabled { background: #2b303a; color: #7d8594; }
QPushButton#secondary { background: #232833; color: #e3e7ee; border: 1px solid #343b49; }
QPushButton#secondary:hover { background: #2b3240; }
QPushButton#danger { background: #8f2f3a; }
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
  background: #1a1f29; border: 1px solid #343b49; border-radius: 8px; padding: 7px 9px;
  selection-background-color: #2f6feb;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
  border: 1px solid #4b86f0;
}
QComboBox::drop-down { border: none; width: 24px; }
QGroupBox {
  border: 1px solid #2a3140; border-radius: 10px; margin-top: 14px; padding: 14px 10px 10px 10px;
  background: #171b22;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #c9d5e8; font-weight: 600; }
QFrame#statusCard {
  background: #121722; border: 1px solid #2d3a52; border-radius: 10px;
}
QFrame#metricCard {
  background: #171d28; border: 1px solid #2d3a52; border-radius: 10px;
}
QLabel#metricValue { font-size: 24px; font-weight: 700; color: #f3f5f8; }
QLabel#stepHint { color: #98a2b3; padding: 2px 0; }
QTableWidget {
  background: #151920; alternate-background-color: #191e27; gridline-color: #2a3140;
  border: 1px solid #2a3140; border-radius: 8px; selection-background-color: #2b4f86;
}
QTableWidget::item { padding: 4px; }
QHeaderView::section { background: #1f2531; color: #d7dce5; padding: 7px; border: none; border-right: 1px solid #2a3140; font-weight: 600; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #3a4354; min-height: 24px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: #4c5a73; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QProgressBar { background: #1d2330; border: 1px solid #343b49; border-radius: 6px; text-align: center; min-height: 18px; }
QProgressBar::chunk { background: #2f6feb; border-radius: 5px; }
QStatusBar { background: #10131a; color: #aab3c2; border-top: 1px solid #232834; }
"""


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
    app.setStyleSheet(STYLESHEET)
    ctx = build_context(config)
    window = MainWindow(ctx)
    window.show()
    return app.exec()
