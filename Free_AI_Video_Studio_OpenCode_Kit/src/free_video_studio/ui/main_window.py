"""Main window: Vietnamese sidebar navigation over a stacked page area."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QScrollArea,
    QStackedWidget,
    QWidget,
)

from .context import AppContext
from .pages.audio_page import AudioPage
from .pages.batch_page import BatchPage
from .pages.compose_page import ComposePage
from .pages.create_page import CreatePage
from .pages.image_page import ImagePage
from .pages.library_page import LibraryPage
from .pages.overview_page import OverviewPage
from .pages.project_page import ProjectPage
from .pages.providers_page import ProvidersPage
from .pages.queue_page import QueuePage
from .pages.settings_page import SettingsPage
from .pages.voice_page import VoicePage

NAV_ITEMS: list[tuple[str, str]] = [
    ("overview", "Tổng quan"),
    ("create", "Tạo nhanh"),
    ("project", "Dự án"),
    ("image", "Tạo ảnh"),
    ("motion", "Chuyển động"),
    ("voice", "Giọng đọc"),
    ("batch", "Hàng loạt"),
    ("queue", "Hàng đợi"),
    ("library", "Thư viện"),
    ("compose", "Ghép video"),
    ("providers", "AI Models"),
    ("audio", "Âm thanh"),
    ("settings", "Cài đặt"),
]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle("Free AI Video Studio V3")
        self.resize(1280, 800)
        self.setMinimumSize(760, 500)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(200)
        self.sidebar.setSpacing(2)
        self.sidebar.setUniformItemSizes(True)
        for key, label in NAV_ITEMS:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.sidebar.addItem(item)
        self.sidebar.currentRowChanged.connect(self._on_nav)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        self._build_pages()

        layout.addWidget(self.sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Sẵn sàng")
        self.comfy_status = QLabel("● ComfyUI: đang kiểm tra")
        self.comfy_status.setObjectName("comfyStatus")
        self.statusBar().addPermanentWidget(self.comfy_status)
        self.sidebar.setCurrentRow(0)

    # -- pages ---------------------------------------------------------
    def _build_pages(self) -> None:
        from ..domain.models import VisualMode

        factories = {
            "overview": lambda: OverviewPage(self.ctx),
            "create": lambda: CreatePage(self.ctx),
            "project": lambda: ProjectPage(self.ctx),
            "image": lambda: ImagePage(self.ctx),
            "motion": lambda: CreatePage(
                self.ctx,
                title="Chuyển động",
                default_mode=VisualMode.MOTION_TRANSFER,
                lock_mode=False,
            ),
            "voice": lambda: VoicePage(self.ctx),
            "batch": lambda: BatchPage(self.ctx),
            "queue": lambda: QueuePage(self.ctx),
            "library": lambda: LibraryPage(self.ctx),
            "compose": lambda: ComposePage(self.ctx),
            "providers": lambda: ProvidersPage(self.ctx),
            "audio": lambda: AudioPage(self.ctx),
            "settings": lambda: SettingsPage(self.ctx),
        }
        for key, _label in NAV_ITEMS:
            page = factories[key]()
            if key == "providers":
                page.connection_status_changed.connect(self._set_comfy_status)  # type: ignore[attr-defined]
            if hasattr(page, "tasks_enqueued"):
                page.tasks_enqueued.connect(lambda: self.goto_page("queue"))  # type: ignore[attr-defined]
            self.pages[key] = page
            scroll_area = QScrollArea()
            scroll_area.setWidgetResizable(True)
            scroll_area.setWidget(page)
            self.stack.addWidget(scroll_area)

    def _set_comfy_status(self, running: bool, detail: str) -> None:
        if running:
            self.comfy_status.setText("● ComfyUI: ĐANG CHẠY")
            self.comfy_status.setStyleSheet("color: #42d392; font-weight: 700; padding: 0 10px;")
        else:
            self.comfy_status.setText("● ComfyUI: chưa kết nối")
            self.comfy_status.setStyleSheet("color: #f06b73; font-weight: 600; padding: 0 10px;")
        self.comfy_status.setToolTip(detail)

    def goto_page(self, key: str) -> None:
        for row, (nav_key, _label) in enumerate(NAV_ITEMS):
            if nav_key == key:
                self.sidebar.setCurrentRow(row)
                return

    def _on_nav(self, row: int) -> None:
        if row < 0:
            return
        previous_page = self.pages.get(NAV_ITEMS[self.stack.currentIndex()][0])
        if previous_page is not None and hasattr(previous_page, "on_hidden"):
            previous_page.on_hidden()  # type: ignore[attr-defined]
        self.stack.setCurrentIndex(row)
        key = NAV_ITEMS[row][0]
        page = self.pages.get(key)
        if page is not None and hasattr(page, "on_shown"):
            page.on_shown()  # type: ignore[attr-defined]

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        worker = getattr(self.ctx.services, "worker", None) if self.ctx.services else None
        if worker is not None:
            worker.stop()
        # Stop optional ComfyUI process started from AI Models page.
        providers_page = self.pages.get("providers")
        manager = getattr(providers_page, "_comfy_manager", None)
        if manager is not None:
            try:
                manager.shutdown()
            except Exception:
                pass
        else:
            proc = getattr(providers_page, "_comfy_process", None)
            if proc is not None:
                try:
                    from PySide6.QtCore import QProcess

                    if proc.state() != QProcess.ProcessState.NotRunning:
                        proc.terminate()
                        if not proc.waitForFinished(2000):
                            proc.kill()
                except Exception:
                    pass
        self.ctx.db.dispose()
        event.accept()
