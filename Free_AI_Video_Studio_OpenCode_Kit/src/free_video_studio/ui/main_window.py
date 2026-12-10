"""Cinematic desktop shell with grouped navigation and a command palette."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from ..infrastructure.db.repositories import get_setting, set_setting
from .context import AppContext
from .pages.audio_page import AudioPage
from .pages.batch_page import BatchPage
from .pages.compose_page import ComposePage
from .pages.create_page import CreatePage
from .pages.guide_page import GuidePage
from .pages.image_page import ImagePage
from .pages.library_page import LibraryPage
from .pages.overview_page import OverviewPage
from .pages.project_page import ProjectPage
from .pages.providers_page import ProvidersPage
from .pages.queue_page import QueuePage
from .pages.settings_page import SettingsPage
from .pages.voice_page import VoicePage

NAV_GROUPS: list[tuple[str, tuple[tuple[str, str], ...]]] = [
    (
        "SÁNG TẠO",
        (
            ("overview", "Tổng quan"),
            ("create", "Tạo nhanh"),
            ("image", "Tạo ảnh"),
            ("motion", "Chuyển động"),
            ("voice", "Giọng đọc"),
            ("batch", "Hàng loạt"),
        ),
    ),
    (
        "KHÔNG GIAN LÀM VIỆC",
        (
            ("project", "Dự án"),
            ("compose", "Ghép video"),
            ("library", "Thư viện"),
            ("queue", "Hàng đợi"),
        ),
    ),
    (
        "HỆ THỐNG",
        (
            ("providers", "AI Engine"),
            ("audio", "Âm thanh"),
            ("guide", "Hướng dẫn"),
            ("settings", "Cài đặt"),
        ),
    ),
]

NAV_ITEMS = [item for _group, items in NAV_GROUPS for item in items]
NAV_ICONS: dict[str, QStyle.StandardPixmap] = {
    "overview": QStyle.StandardPixmap.SP_DirHomeIcon,
    "create": QStyle.StandardPixmap.SP_MediaPlay,
    "image": QStyle.StandardPixmap.SP_FileDialogContentsView,
    "motion": QStyle.StandardPixmap.SP_MediaSeekForward,
    "voice": QStyle.StandardPixmap.SP_MediaVolume,
    "batch": QStyle.StandardPixmap.SP_FileDialogListView,
    "project": QStyle.StandardPixmap.SP_FileDialogDetailedView,
    "compose": QStyle.StandardPixmap.SP_MediaPlay,
    "library": QStyle.StandardPixmap.SP_DirOpenIcon,
    "queue": QStyle.StandardPixmap.SP_DialogApplyButton,
    "providers": QStyle.StandardPixmap.SP_ComputerIcon,
    "audio": QStyle.StandardPixmap.SP_MediaVolume,
    "guide": QStyle.StandardPixmap.SP_DialogHelpButton,
    "settings": QStyle.StandardPixmap.SP_FileDialogInfoView,
}


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle("Make_video · Free AI Video Studio")
        self.resize(1360, 860)
        self.setMinimumSize(760, 500)
        self._current_page_key: str | None = None
        self._nav_rows: dict[str, int] = {}
        self._row_to_nav_key: dict[int, str] = {}
        self._header_rows: list[int] = []
        self._page_indexes: dict[str, int] = {}

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("topbar")
        topbar_layout = QHBoxLayout(topbar)
        topbar_layout.setContentsMargins(18, 10, 18, 10)
        topbar_layout.setSpacing(12)
        self.sidebar_toggle = QPushButton("Thu gọn")
        self.sidebar_toggle.setObjectName("secondary")
        self.sidebar_toggle.setAccessibleName("Thu gọn thanh điều hướng")
        self.sidebar_toggle.clicked.connect(self.toggle_sidebar)
        topbar_layout.addWidget(self.sidebar_toggle)

        brand = QVBoxLayout()
        brand.setSpacing(0)
        product = QLabel("MAKE VIDEO")
        product.setObjectName("topbarTitle")
        self.page_context = QLabel("Tổng quan")
        self.page_context.setObjectName("topbarContext")
        brand.addWidget(product)
        brand.addWidget(self.page_context)
        topbar_layout.addLayout(brand, 1)

        self.command_button = QPushButton("Tìm nhanh  ·  Ctrl+K")
        self.command_button.setObjectName("secondary")
        self.command_button.setAccessibleName("Tìm màn hình, phím tắt Ctrl+K")
        self.command_button.clicked.connect(self.open_command_palette)
        topbar_layout.addWidget(self.command_button)
        self.guide_button = QPushButton("Hướng dẫn")
        self.guide_button.setObjectName("secondary")
        self.guide_button.setAccessibleName("Mở hướng dẫn sử dụng")
        self.guide_button.clicked.connect(lambda: self.goto_page("guide"))
        topbar_layout.addWidget(self.guide_button)
        self.new_video_button = QPushButton("Tạo video")
        self.new_video_button.clicked.connect(lambda: self.goto_page("create"))
        topbar_layout.addWidget(self.new_video_button)
        root.addWidget(topbar)

        workspace = QWidget()
        workspace_layout = QHBoxLayout(workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(224)
        self.sidebar.setSpacing(1)
        self.sidebar.setUniformItemSizes(False)
        self.sidebar.setIconSize(QSize(18, 18))
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar.setAccessibleName("Điều hướng chính")
        style = QApplication.style()
        for group, items in NAV_GROUPS:
            header = QListWidgetItem(group)
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            header.setData(Qt.ItemDataRole.AccessibleTextRole, group)
            self.sidebar.addItem(header)
            self._header_rows.append(self.sidebar.count() - 1)
            for key, label in items:
                item = QListWidgetItem(style.standardIcon(NAV_ICONS[key]), label)
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setData(Qt.ItemDataRole.AccessibleTextRole, label)
                item.setToolTip(label)
                self.sidebar.addItem(item)
                row = self.sidebar.count() - 1
                self._nav_rows[key] = row
                self._row_to_nav_key[row] = key
        self.sidebar.currentRowChanged.connect(self._on_nav)
        workspace_layout.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        self._build_pages()
        workspace_layout.addWidget(self.stack, 1)
        root.addWidget(workspace, 1)
        self.setCentralWidget(central)

        self.statusBar().showMessage(f"Workspace · {ctx.layout.root}")
        self.free_status = QLabel("FREE_ONLY  ·  Không gọi API trả phí")
        self.free_status.setToolTip("Chính sách miễn phí luôn bật; không tự gọi dịch vụ tính phí.")
        self.statusBar().addPermanentWidget(self.free_status)
        self.comfy_status = QLabel("● ComfyUI: đang kiểm tra")
        self.comfy_status.setObjectName("comfyStatus")
        self.comfy_status.setProperty("connected", "false")
        self.statusBar().addPermanentWidget(self.comfy_status)

        with ctx.db.session() as session:
            collapsed = bool(get_setting(session, "sidebar_collapsed", False))
        self._sidebar_collapsed = collapsed
        self._apply_sidebar_state()
        self._command_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self._command_shortcut.activated.connect(self.open_command_palette)
        self._guide_shortcut = QShortcut(QKeySequence("F1"), self)
        self._guide_shortcut.activated.connect(lambda: self.goto_page("guide"))
        self.sidebar.setCurrentRow(self._nav_rows["overview"])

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
            "guide": lambda: GuidePage(self.ctx),
            "settings": lambda: SettingsPage(self.ctx),
        }
        for key, _label in NAV_ITEMS:
            page = factories[key]()
            if key == "providers":
                page.connection_status_changed.connect(self._set_comfy_status)  # type: ignore[attr-defined]
            if hasattr(page, "tasks_enqueued"):
                page.tasks_enqueued.connect(lambda: self.goto_page("queue"))  # type: ignore[attr-defined]
            self.pages[key] = page
            self._page_indexes[key] = self.stack.count()
            scroll_area = QScrollArea()
            scroll_area.setWidgetResizable(True)
            scroll_area.setWidget(page)
            self.stack.addWidget(scroll_area)

    def toggle_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        with self.ctx.db.session() as session:
            set_setting(session, "sidebar_collapsed", self._sidebar_collapsed)
        self._apply_sidebar_state()

    def _apply_sidebar_state(self) -> None:
        self.sidebar.setFixedWidth(68 if self._sidebar_collapsed else 224)
        for row in self._header_rows:
            self.sidebar.setRowHidden(row, self._sidebar_collapsed)
        for key, row in self._nav_rows.items():
            item = self.sidebar.item(row)
            _nav_key, label = next(entry for entry in NAV_ITEMS if entry[0] == key)
            item.setText("" if self._sidebar_collapsed else label)
            item.setToolTip(label)
        self.sidebar_toggle.setText("Mở menu" if self._sidebar_collapsed else "Thu gọn")
        self.sidebar_toggle.setAccessibleName(
            "Mở thanh điều hướng" if self._sidebar_collapsed else "Thu gọn thanh điều hướng"
        )

    def _set_comfy_status(self, running: bool, detail: str) -> None:
        label = getattr(self, "comfy_status", None)
        if label is None:
            return
        if running:
            label.setText("● ComfyUI: ĐÃ KẾT NỐI")
        else:
            label.setText("● ComfyUI: chưa kết nối")
        label.setProperty("connected", "true" if running else "false")
        label.style().unpolish(label)
        label.style().polish(label)
        label.setToolTip(detail)

    def open_command_palette(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Tìm nhanh")
        dialog.setAccessibleName("Tìm nhanh trong ứng dụng")
        dialog.resize(500, 460)
        layout = QVBoxLayout(dialog)
        heading = QLabel("Bạn muốn mở màn hình nào?")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        search = QLineEdit()
        search.setPlaceholderText("Tìm màn hình…")
        search.setAccessibleName("Tìm màn hình")
        layout.addWidget(search)
        results = QListWidget()
        results.setAccessibleName("Kết quả tìm màn hình")
        for key, label in NAV_ITEMS:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            results.addItem(item)
        layout.addWidget(results, 1)

        def filter_results(text: str) -> None:
            visible_rows = []
            query = text.casefold().strip()
            for row in range(results.count()):
                item = results.item(row)
                match = query in item.text().casefold()
                item.setHidden(not match)
                if match:
                    visible_rows.append(row)
            results.setCurrentRow(visible_rows[0] if visible_rows else -1)

        def choose_current() -> None:
            item = results.currentItem()
            if item is not None and not item.isHidden():
                self.goto_page(str(item.data(Qt.ItemDataRole.UserRole)))
                dialog.accept()

        search.textChanged.connect(filter_results)
        search.returnPressed.connect(choose_current)
        results.itemActivated.connect(lambda _item: choose_current())
        dialog.show()
        search.setFocus()
        dialog.exec()

    def goto_page(self, key: str) -> None:
        row = self._nav_rows.get(key)
        if row is not None:
            self.sidebar.setCurrentRow(row)

    def _on_nav(self, row: int) -> None:
        key = self._row_to_nav_key.get(row)
        if key is None or key == self._current_page_key:
            return
        previous_page = self.pages.get(self._current_page_key or "")
        if previous_page is not None and hasattr(previous_page, "on_hidden"):
            previous_page.on_hidden()  # type: ignore[attr-defined]
        self.stack.setCurrentIndex(self._page_indexes[key])
        self._current_page_key = key
        label = next(label for item_key, label in NAV_ITEMS if item_key == key)
        self.page_context.setText(label)
        page = self.pages.get(key)
        if page is not None and hasattr(page, "on_shown"):
            page.on_shown()  # type: ignore[attr-defined]

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        worker = getattr(self.ctx.services, "worker", None) if self.ctx.services else None
        if worker is not None:
            worker.stop()
        providers_page = self.pages.get("providers")
        manager = getattr(providers_page, "_comfy_manager", None)
        if manager is not None:
            manager.shutdown()
        voicebox_manager = self.ctx.extras.get("voicebox_manager")
        if voicebox_manager is not None:
            try:
                voicebox_manager.stop()
            except Exception as exc:  # noqa: BLE001 - do not exit with a managed child alive
                QMessageBox.critical(
                    self,
                    "Không thể dừng Voicebox",
                    f"Ứng dụng chưa đóng để tránh để Voicebox chạy ngầm.\n\n{exc}",
                )
                event.ignore()
                return
        self.ctx.db.dispose()
        event.accept()
