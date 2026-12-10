"""VS Code-inspired main window shell for Make_video.

Layout:
  [Menu Bar]
  [Command Palette overlay]
  [Activity Bar] [Central Tabbed Workspace] [Inspector Dock]
  [Bottom Panel: Logs | Output | Tasks]
  [Status Bar]
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QByteArray, QRectF, Qt, QSize, QTimer
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .components import GuidancePanel, NotificationManager, OnboardingWizard
from .context import AppContext
from .design_system import apply_theme, tokens_for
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

# ---------------------------------------------------------------------------
# Activity bar items: (key, icon, tooltip, page_key)
# ---------------------------------------------------------------------------
ACTIVITY_BAR_ITEMS = [
    ("home", "M3 10.5 12 3l9 7.5M5.5 9v11h13V9M9 20v-6h6v6", "Tổng quan", "overview"),
    ("explorer", "M3 6h7l2 2h9v11H3zM3 10h18", "Dự án & tài nguyên", "project"),
    ("videocam", "M3 6h12v12H3zM15 10l6-3v10l-6-3z", "Tạo video AI", "create"),
    ("image", "M3 4h18v16H3zM4 17l5-5 4 4 3-3 5 5M8 9h.01", "Tạo ảnh", "image"),
    ("voice", "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM6 10v1a6 6 0 0 0 12 0v-1M12 17v4M9 21h6", "Voice Studio", "voice"),
    ("audio", "M3 12h2l2-6 4 12 4-12 3 6h3", "Âm thanh", "audio"),
    ("editor", "M3 7l18-4M3 7v14l18-4V3M3 12l18-4M8 6v14M16 4v14", "Ghép video", "compose"),
    ("assets", "M3 4h8v7H3zM13 4h8v7h-8zM3 13h8v7H3zM13 13h8v7h-8z", "Thư viện", "library"),
    ("queue", "M9 6h12M9 12h12M9 18h12M3 6l1 1 2-2M3 12l1 1 2-2M3 18l1 1 2-2", "Hàng đợi", "queue"),
    ("settings", "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.7 2.9-.2-.1a1.7 1.7 0 0 0-1.8 0l-.2.1h-3.4l-.1-.2a1.7 1.7 0 0 0-1.5-1l-.2-.1-1.7-2.9.1-.2a1.7 1.7 0 0 0 0-1.8l-.1-.2V10l.2-.1a1.7 1.7 0 0 0 1-1.5l.1-.2 2.9-1.7.2.1a1.7 1.7 0 0 0 1.8 0l.2-.1h3.4l.1.2a1.7 1.7 0 0 0 1.5 1l.2.1 1.7 2.9-.1.2a1.7 1.7 0 0 0 0 1.8l.1.2v3.4z", "Cài đặt", "settings"),
]

ACTIVITY_TO_PAGE = {item[0]: item[3] for item in ACTIVITY_BAR_ITEMS}


class _LazyPagesDict(dict):
    """dict that creates page widgets on first access via MainWindow._get_page."""

    def __init__(self, owner: "MainWindow") -> None:
        super().__init__()
        self._owner = owner

    def __missing__(self, key: str) -> QWidget:
        page = self._owner._get_page(key)
        if page is not None:
            self[key] = page
        return page


class ActivityBarItem(QPushButton):
    """Single clickable icon item in the VS Code activity bar."""

    def __init__(self, key: str, svg_paths: str, tooltip: str) -> None:
        super().__init__()
        self.key = key
        self.svg_paths = svg_paths
        self._inactive_color = "#969696"
        self._active_color = "#FFFFFF"
        self._normal_icon = QIcon()
        self._selected_icon = QIcon()
        self.setCheckable(True)
        self.setAutoExclusive(False)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setFixedSize(44, 44)
        self.setObjectName("activityBarItem")
        self.toggled.connect(self._sync_icon)
        self.set_icon_colors(self._inactive_color, self._active_color)

    def set_icon_colors(self, inactive: str, active: str) -> None:
        self._inactive_color = inactive
        self._active_color = active
        self._normal_icon = self._render_icon(inactive)
        self._selected_icon = self._render_icon(active)
        self._sync_icon(self.isChecked())

    def _render_icon(self, color: str) -> QIcon:
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
            'viewBox="0 0 24 24">'
            f'<path d="{self.svg_paths}" fill="none" stroke="{color}" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
            "</svg>"
        )
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, QRectF(4, 4, 56, 56))
        painter.end()
        return QIcon(pixmap)

    def _sync_icon(self, checked: bool) -> None:
        self.setIcon(self._selected_icon if checked else self._normal_icon)


class CommandPalette(QFrame):
    """Ctrl+Shift+P command palette overlay."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("commandPalette")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Nhập lệnh… (Ctrl+Shift+P)")
        self.edit.setObjectName("commandPaletteInput")
        layout.addWidget(self.edit)
        self.results = QListWidget()
        self.results.setObjectName("commandPaletteResults")
        layout.addWidget(self.results, 1)
        self.setFixedWidth(420)
        self.setFixedHeight(0)
        self.setVisible(False)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.edit.setFocus()
        # Position under menu bar
        if self.parentWidget() is not None:
            p = self.parentWidget()
            self.move(40, 40)


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._theme_name = str(ctx.extras.get("theme", "dark"))
        self.setWindowTitle("Make_video · Free AI Video Studio")
        self.resize(1400, 900)
        self.setMinimumSize(800, 480)
        self._current_page_key: Optional[str] = None
        self._page_tabs: dict[str, int] = {}
        self._tab_to_key: dict[int, str] = {}
        self._activity_items: dict[str, ActivityBarItem] = {}
        self._page_scroll_areas: dict[str, QScrollArea] = {}
        self.notifications = NotificationManager(self)

        # ---------- Menu bar ----------
        self._build_menu_bar()

        # ---------- Root layout ----------
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Command palette overlay (positioned absolutely later)
        self.command_palette = CommandPalette(central)
        self.command_palette.hide()

        # Middle: activity bar | editor | inspector (horizontal)
        middle = QHBoxLayout()
        middle.setContentsMargins(0, 0, 0, 0)
        middle.setSpacing(0)

        # Activity bar (left)
        self.activity_bar = QFrame()
        self.activity_bar.setObjectName("activityBar")
        self.activity_bar.setFixedWidth(56)
        ab_layout = QVBoxLayout(self.activity_bar)
        ab_layout.setContentsMargins(4, 10, 4, 10)
        ab_layout.setSpacing(6)
        self._activity_layout = ab_layout

        top_label = QLabel("MAKE VIDEO")
        top_label.setObjectName("activityBarLabel")
        top_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top_label.setWordWrap(True)
        ab_layout.addWidget(top_label)

        for key, svg_paths, tooltip, _page_key in ACTIVITY_BAR_ITEMS:
            item = ActivityBarItem(key, svg_paths, tooltip)
            item.clicked.connect(lambda checked, k=key: self._activate_activity(k))
            self._activity_items[key] = item
            ab_layout.addWidget(item)
        ab_layout.addStretch(1)
        middle.addWidget(self.activity_bar)

        # Editor area (tabs + stacked pages)
        editor = QFrame()
        editor.setObjectName("editorArea")
        editor_layout = QVBoxLayout(editor)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(0)

        # Tab bar
        self.tab_widget = QTabWidget()
        self.tab_widget.setObjectName("mainTabs")
        self.tab_widget.setMovable(True)
        self.tab_widget.setTabsClosable(True)
        tab_bar = self.tab_widget.tabBar()
        tab_bar.setUsesScrollButtons(True)
        tab_bar.setExpanding(False)
        tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
        self.tab_widget.tabCloseRequested.connect(self._close_tab)
        self.tab_widget.currentChanged.connect(self._on_tab_changed)
        editor_layout.addWidget(self.tab_widget)

        # Stacked pages (behind tabs)
        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        self._build_pages()
        editor_layout.addWidget(self.stack, 1)

        middle.addWidget(editor, 1)
        root.addLayout(middle, 1)

        # Inspector dock (right)
        self.inspector = QDockWidget("Thuộc tính", self)
        self.inspector.setObjectName("inspector")
        self.inspector.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        inspector_content = QWidget()
        inspector_layout = QVBoxLayout(inspector_content)
        inspector_layout.setContentsMargins(12, 12, 12, 12)
        inspector_layout.setSpacing(10)
        self.inspector_title = QLabel("Chọn một tài nguyên")
        self.inspector_title.setObjectName("sectionTitle")
        inspector_layout.addWidget(self.inspector_title)
        self.inspector_content = QTextEdit()
        self.inspector_content.setReadOnly(True)
        self.inspector_content.setPlaceholderText(
            "Chọn dự án, cảnh, hoặc tệp để xem thuộc tính…"
        )
        inspector_layout.addWidget(self.inspector_content, 1)
        self.inspector_btn = QPushButton("Ẩn bảng bên phải")
        self.inspector_btn.setObjectName("secondary")
        self.inspector_btn.clicked.connect(lambda: self.inspector.setVisible(False))
        inspector_layout.addWidget(self.inspector_btn)
        self.inspector.setWidget(inspector_content)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.inspector)
        self.inspector.setVisible(False)

        # ---------- Bottom panel ----------
        self.bottom_panel = QFrame()
        self.bottom_panel.setObjectName("bottomPanel")
        self.bottom_panel.setFixedHeight(0)
        self.bottom_panel.setVisible(False)
        bp_layout = QVBoxLayout(self.bottom_panel)
        bp_layout.setContentsMargins(0, 0, 0, 0)
        bp_layout.setSpacing(0)
        self.bottom_tabs = QTabWidget()
        self.bottom_tabs.setObjectName("bottomTabBar")
        self.bottom_logs = QTextEdit()
        self.bottom_logs.setReadOnly(True)
        self.bottom_logs.setPlaceholderText("Logs…")
        self.bottom_tabs.addTab(self.bottom_logs, "Logs")
        self.bottom_output = QTextEdit()
        self.bottom_output.setReadOnly(True)
        self.bottom_output.setPlaceholderText("Output…")
        self.bottom_tabs.addTab(self.bottom_output, "Output")
        self.bottom_tasks = QTextEdit()
        self.bottom_tasks.setReadOnly(True)
        self.bottom_tasks.setPlaceholderText("Tasks…")
        self.bottom_tabs.addTab(self.bottom_tasks, "Tasks")
        bp_layout.addWidget(self.bottom_tabs)
        root.addWidget(self.bottom_panel)

        # ---------- Status bar ----------
        self.statusBar().setObjectName("mainStatusBar")
        self.status_label = QLabel("Sẵn sàng")
        self.status_label.setObjectName("muted")
        self.statusBar().addWidget(self.status_label)
        self.statusBar().addPermanentWidget(QLabel("FREE_ONLY · Không gọi API trả phí"))
        self.comfy_status = QLabel("● ComfyUI: chưa kết nối")
        self.comfy_status.setObjectName("comfyStatus")
        self.comfy_status.setProperty("connected", "false")
        self.statusBar().addPermanentWidget(self.comfy_status)
        self.voicebox_status = QLabel("● Voicebox: đang kiểm tra")
        self.voicebox_status.setObjectName("voiceboxStatusIdle")
        self.statusBar().addPermanentWidget(self.voicebox_status)

        self.setCentralWidget(central)
        self._update_activity_bar_metrics()
        self._update_activity_icons(self._theme_name)

        # ---------- Wire Voicebox service ----------
        vb_service = self.ctx.extras.get("voicebox_service")
        if vb_service is not None:
            vb_service.state_changed.connect(self._on_voicebox_state)
            vb_service.url_changed.connect(self._on_voicebox_url)

        # ---------- Shortcuts ----------
        self._cmd_shortcut = QShortcut(QKeySequence("Ctrl+Shift+P"), self)
        self._cmd_shortcut.activated.connect(self._toggle_command_palette)
        self._guide_shortcut = QShortcut(QKeySequence("F1"), self)
        self._guide_shortcut.activated.connect(lambda: self._activate_activity("home"))

        # Open home by default
        self._activate_activity("home")

        # First-launch onboarding
        self._check_onboarding()

    # -------- Menu bar --------
    def _build_menu_bar(self) -> None:
        mb = self.menuBar()
        mb.setObjectName("topbar")

        file_menu = QMenu("&Tệp", self)
        file_menu.addAction("Mở dự án…", self._open_project)
        file_menu.addAction("Tạo dự án mới", self._new_project)
        file_menu.addSeparator()
        file_menu.addAction("Thoát", self.close)
        mb.addMenu(file_menu)

        view_menu = QMenu("&Xem", self)
        view_menu.addAction("Bảng bên phải", lambda: self.inspector.setVisible(not self.inspector.isVisible()))
        view_menu.addAction("Bảng dưới", self._toggle_bottom_panel)
        view_menu.addSeparator()
        view_menu.addAction("Giao diện tối", lambda: self._set_theme("dark"))
        view_menu.addAction("Giao diện sáng", lambda: self._set_theme("light"))
        mb.addMenu(view_menu)

        project_menu = QMenu("&Dự án", self)
        project_menu.addAction("Tạo mới", self._new_project)
        project_menu.addAction("Mở…", self._open_project)
        project_menu.addAction("Import JSON…", self._import_project)
        mb.addMenu(project_menu)

        tools_menu = QMenu("&Công cụ", self)
        tools_menu.addAction("Khởi động Voicebox", self._start_voicebox_from_menu)
        tools_menu.addAction("Dừng Voicebox", self._stop_voicebox_from_menu)
        tools_menu.addAction("Sửa cài đặt Voicebox", self._repair_voicebox_from_menu)
        mb.addMenu(tools_menu)

        help_menu = QMenu("&Trợ giúp", self)
        help_menu.addAction("Hướng dẫn (F1)", lambda: self._activate_activity("home"))
        help_menu.addAction("Phím tắt", self._show_shortcuts)
        mb.addMenu(help_menu)

    # -------- Page management --------
    def _build_pages(self) -> None:
        self._page_factories = {
            "overview": lambda: OverviewPage(self.ctx),
            "create": lambda: CreatePage(self.ctx),
            "motion": lambda: CreatePage(
                self.ctx,
                title="Chuyển động",
                default_mode=__import__(
                    "free_video_studio.domain.models", fromlist=["VisualMode"]
                ).VisualMode.MOTION_TRANSFER,
                lock_mode=False,
            ),
            "project": lambda: ProjectPage(self.ctx),
            "image": lambda: ImagePage(self.ctx),
            "voice": lambda: VoicePage(self.ctx),
            "audio": lambda: AudioPage(self.ctx),
            "batch": lambda: BatchPage(self.ctx),
            "queue": lambda: QueuePage(self.ctx),
            "library": lambda: LibraryPage(self.ctx),
            "compose": lambda: ComposePage(self.ctx),
            "providers": lambda: ProvidersPage(self.ctx),
            "guide": lambda: GuidePage(self.ctx),
            "settings": lambda: SettingsPage(self.ctx),
        }
        # Pages are created lazily on first access via _LazyPagesDict.
        self.pages: _LazyPagesDict = _LazyPagesDict(self)
        self._page_connected: dict[str, bool] = {}

    def _get_page(self, key: str) -> QWidget | None:
        if key in self.pages:
            return self.pages[key]
        factory = self._page_factories.get(key)
        if factory is None:
            return None
        page = factory()
        self.pages[key] = page
        scroll_area = QScrollArea()
        scroll_area.setObjectName(f"{key}PageScrollArea")
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_area.setWidget(page)
        self._page_scroll_areas[key] = scroll_area
        self.stack.addWidget(scroll_area)
        # Connect page signals to main window once.
        if key == "providers":
            page.connection_status_changed.connect(self._set_comfy_status)  # type: ignore[attr-defined]
        if hasattr(page, "tasks_enqueued"):
            page.tasks_enqueued.connect(lambda: self._activate_activity("queue"))  # type: ignore[attr-defined]
            page.tasks_enqueued.connect(lambda: self.notify("Đã xếp task vào hàng đợi", "info", 3000))  # type: ignore[attr-defined]
        self._page_connected[key] = True
        return page

    def _activate_activity(self, key: str) -> None:
        page_key = ACTIVITY_TO_PAGE.get(key, key)
        # Update activity bar selection
        for k, item in self._activity_items.items():
            item.setChecked(k == key)
        # Open or focus tab
        if page_key in self._page_tabs:
            idx = self._page_tabs[page_key]
            self.tab_widget.setCurrentIndex(idx)
        else:
            self._open_tab(page_key)
        self._current_page_key = page_key

    def _open_tab(self, key: str) -> None:
        page = self._get_page(key)
        if page is None:
            return
        # Show page in stack
        page_container = self._page_scroll_areas[key]
        self.stack.setCurrentWidget(page_container)
        # Add tab
        label = next(
            (lbl for k, _icon, lbl, pk in ACTIVITY_BAR_ITEMS if pk == key),
            key.title(),
        )
        idx = self.tab_widget.addTab(page_container, label)
        self._page_tabs[key] = idx
        self._tab_to_key[idx] = key
        self.tab_widget.setCurrentIndex(idx)
        if hasattr(page, "on_shown"):
            page.on_shown()

    def _close_tab(self, index: int) -> None:
        key = self._tab_to_key.get(index)
        if key is None:
            return
        page = self._get_page(key)
        if page is not None and hasattr(page, "on_hidden"):
            page.on_hidden()
        self.tab_widget.removeTab(index)
        self._page_tabs.pop(key, None)
        self._tab_to_key.pop(index, None)
        # Rebuild index map
        new_map = {}
        for i in range(self.tab_widget.count()):
            new_map[i] = self._tab_to_key.pop(i, None) if i in self._tab_to_key else None
        # Actually just rebuild from widget data
        self._tab_to_key = {}
        for i in range(self.tab_widget.count()):
            w = self.tab_widget.widget(i)
            for k, page_container in self._page_scroll_areas.items():
                if page_container is w:
                    self._tab_to_key[i] = k
                    self._page_tabs[k] = i
                    break
        if self.tab_widget.count() == 0:
            self._activate_activity("home")

    def _on_tab_changed(self, index: int) -> None:
        if index < 0:
            return
        key = self._tab_to_key.get(index)
        if key is None:
            return
        previous_key = self._current_page_key
        if previous_key is not None and previous_key != key:
            previous_page = self._get_page(previous_key)
            if previous_page is not None and hasattr(previous_page, "on_hidden"):
                previous_page.on_hidden()
        if key == self._current_page_key:
            return
        self._current_page_key = key
        # Sync activity bar
        for act_key, page_key in ACTIVITY_TO_PAGE.items():
            if page_key == key:
                for k, item in self._activity_items.items():
                    item.setChecked(k == act_key)
                break
        page = self._get_page(key)
        if page is not None and hasattr(page, "on_shown"):
            page.on_shown()

    # -------- Actions --------
    def _new_project(self) -> None:
        self._activate_activity("project")

    def _open_project(self) -> None:
        self.status_label.setText("Mở dự án…")

    def _import_project(self) -> None:
        self.status_label.setText("Import JSON dự án…")

    def _toggle_bottom_panel(self) -> None:
        visible = not self.bottom_panel.isVisible()
        self.bottom_panel.setVisible(visible)
        self.bottom_panel.setFixedHeight(200 if visible else 0)

    def _apply_theme(self, theme: str) -> None:
        apply_theme(QApplication.instance(), theme)
        self._theme_name = theme
        self.ctx.extras["theme"] = theme
        self._update_activity_icons(theme)

    def _set_theme(self, theme: str) -> None:
        self._apply_theme(theme)
        with self.ctx.db.session() as session:
            from ..infrastructure.db.repositories import set_setting
            set_setting(session, "theme", theme)

    def _update_activity_icons(self, theme: str) -> None:
        resolved_theme = theme
        if theme == "system":
            resolved_theme = (
                "light"
                if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light
                else "dark"
            )
        colors = tokens_for(resolved_theme)
        for item in self._activity_items.values():
            item.set_icon_colors(colors.secondary_text, "#FFFFFF")

    def _update_activity_bar_metrics(self) -> None:
        scale = min(self.width() / 1400, self.height() / 900)
        button_size = max(36, min(52, round(52 * scale)))
        icon_size = max(18, min(28, round(26 * scale)))
        spacing = max(3, min(8, round(8 * scale)))
        self.activity_bar.setFixedWidth(button_size + 16)
        self._activity_layout.setSpacing(spacing)
        for item in self._activity_items.values():
            item.setFixedSize(button_size, button_size)
            item.setIconSize(QSize(icon_size, icon_size))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        if hasattr(self, "_activity_items"):
            self._update_activity_bar_metrics()

    def _start_voicebox_from_menu(self) -> None:
        vb = self.ctx.extras.get("voicebox_service")
        if vb is not None:
            vb.start(install_if_missing=True)

    def _stop_voicebox_from_menu(self) -> None:
        vb = self.ctx.extras.get("voicebox_service")
        if vb is not None:
            vb.stop()

    def _repair_voicebox_from_menu(self) -> None:
        vb = self.ctx.extras.get("voicebox_service")
        if vb is not None:
            vb.repair()

    def _toggle_command_palette(self) -> None:
        self.command_palette.setVisible(not self.command_palette.isVisible())
        if self.command_palette.isVisible():
            self.command_palette.edit.setFocus()

    def _show_shortcuts(self) -> None:
        QMessageBox.information(
            self,
            "Phím tắt",
            "Ctrl+Shift+P: Lệnh nhanh\n"
            "F1: Hướng dẫn\n"
            "Ctrl+N: Dự án mới\n"
            "Ctrl+O: Mở dự án",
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

    def _on_voicebox_state(self, state: str, detail: str, error: str) -> None:
        label = getattr(self, "voicebox_status", None)
        if label is None:
            return
        icons = {
            "READY": ("● Voicebox: sẵn sàng", "Ok"),
            "INSTALLING": ("⟳ Voicebox: đang cài…", "Busy"),
            "STARTING": ("⟳ Voicebox: đang khởi động…", "Busy"),
            "STOPPED": ("○ Voicebox: đã dừng", "Idle"),
            "FAILED": ("✕ Voicebox: lỗi", "Error"),
            "NOT_INSTALLED": ("○ Voicebox: chưa cài", "Idle"),
        }
        text, state_key = icons.get(state, (f"● Voicebox: {state}", "Idle"))
        label.setText(text)
        label.setObjectName(f"voiceboxStatus{state_key}")
        label.style().unpolish(label)
        label.style().polish(label)
        label.setToolTip(detail or (error or ""))
        self.status_label.setText(detail or f"Voicebox: {state}")

    def _on_voicebox_url(self, url: str) -> None:
        self.status_label.setText(f"Voicebox sẵn sàng tại {url}")

    # -------- Notifications --------
    def notify(self, message: str, level: str = "info", duration_ms: int = 4000) -> None:
        """Show a non-blocking toast notification (info/success/warning/error)."""
        self.notifications.show(message, level, duration_ms)

    # -------- Onboarding --------
    def _check_onboarding(self) -> None:
        """Show onboarding wizard on first launch."""
        try:
            with self.ctx.db.session() as session:
                if get_setting(session, "onboarded") == "1":
                    return
        except Exception:  # noqa: BLE001
            return
        # Defer until window is visible so the dialog is centered correctly.
        from PySide6.QtCore import QTimer

        QTimer.singleShot(100, self._show_onboarding)

    def _show_onboarding(self) -> None:
        wizard = OnboardingWizard(self.ctx, self)
        wizard.exec()

    def goto_page(self, key: str) -> None:
        """Backward-compatible shim: activate activity bar item for given page key."""
        self._activate_activity(key)

    def closeEvent(self, event):  # noqa: N802 - Qt API
        worker = getattr(self.ctx.services, "worker", None) if self.ctx.services else None
        if worker is not None:
            worker.stop()
        providers_page = self.pages.get("providers")
        comfy_manager = getattr(providers_page, "_comfy_manager", None)
        if comfy_manager is not None:
            comfy_manager.shutdown()
        vb_service = self.ctx.extras.get("voicebox_service")
        if vb_service is not None:
            try:
                vb_service.shutdown()
            except Exception:  # noqa: BLE001
                pass
        vb_manager = self.ctx.extras.get("voicebox_manager")
        if vb_manager is not None and hasattr(vb_manager, "stop"):
            try:
                vb_manager.stop()
            except Exception:  # noqa: BLE001
                pass
        self.ctx.db.dispose()
        event.accept()
