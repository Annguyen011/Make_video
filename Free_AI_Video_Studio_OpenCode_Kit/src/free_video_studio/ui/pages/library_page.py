"""Thư viện: assets thật trên đĩa với provenance."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...domain.errors import StudioError
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async
from ..components import GuidancePanel
from .common import ImagePreview, format_ms, open_path, show_error


class LibraryPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        layout = QVBoxLayout(self)
        title = QLabel("Thư viện")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(GuidancePanel(
            "Hướng dẫn Thư viện",
            "Bấm Import để thêm ảnh/video/audio từ máy. Chọn file để xem preview/metadata. "
            "Với video, có thể bấm ‘Thêm vào Ghép video’ để đưa sang màn Ghép video. "
            "Thư viện dùng được ngay cả khi chưa có AI.",
            action_text="Mở Ghép video",
            action=lambda: self.window().goto_page("compose") if hasattr(self.window(), "goto_page") else None,
        ))
        buttons = QHBoxLayout()
        self.import_btn = QPushButton("Import tệp…")
        self.import_btn.clicked.connect(self._import)
        self.open_btn = QPushButton("Mở thư mục asset")
        self.open_btn.setObjectName("secondary")
        self.open_btn.clicked.connect(lambda: open_path(self.ctx.layout.root / "assets"))
        self.use_btn = QPushButton("Thêm vào Ghép video")
        self.use_btn.setObjectName("secondary")
        self.use_btn.clicked.connect(self._add_to_compose)
        self.delete_btn = QPushButton("Xóa…")
        self.delete_btn.setObjectName("secondary")
        self.delete_btn.clicked.connect(self._delete)
        for b in (self.import_btn, self.open_btn, self.use_btn, self.delete_btn):
            buttons.addWidget(b)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        row = QHBoxLayout()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Loại", "Tên", "Kích thước", "Thời lượng", "Nguồn"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        row.addWidget(self.table, 2)
        self.preview = ImagePreview()
        row.addWidget(self.preview, 1)
        layout.addLayout(row, 1)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        layout.addWidget(self.status)
        self._items = []

    def on_shown(self) -> None:
        self.reload()

    def reload(self) -> None:
        if self.ctx.services is None:
            return
        try:
            assets = self.ctx.services.assets.list_assets()
        except StudioError as exc:
            show_error(self, exc)
            return
        self._items = assets
        self.table.setRowCount(len(assets))
        for row, asset in enumerate(assets):
            values = [
                asset.kind,
                Path(asset.relative_path).name,
                f"{asset.size_bytes / 1024:.0f} KiB",
                format_ms(asset.duration_ms),
                asset.source_type,
            ]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
        self.status.setText(f"{len(assets)} asset trong workspace.")

    def _selected(self):
        row = self.table.currentRow()
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def _selection_changed(self) -> None:
        asset = self._selected()
        if asset and asset.kind == "image":
            self.preview.show_path(asset.absolute_path)
        elif asset:
            self.preview.setText(f"{asset.kind}\n{Path(asset.relative_path).name}")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import ảnh/video/audio",
            "",
            "Media (*.png *.jpg *.jpeg *.webp *.mp4 *.webm *.mov *.mkv *.wav *.mp3 *.m4a *.flac)",
        )
        if not path:
            return
        self.import_btn.setEnabled(False)

        def done(_asset) -> None:
            self.import_btn.setEnabled(True)
            self.reload()

        def failed(msg: str) -> None:
            self.import_btn.setEnabled(True)
            QMessageBox.warning(self, "Import thất bại", msg)

        run_async(
            self.ctx.services.assets.import_file,  # type: ignore[union-attr]
            Path(path),
            on_result=safe_callback(self, done),
            on_error=safe_callback(self, failed),
        )

    def _add_to_compose(self) -> None:
        asset = self._selected()
        if asset is None:
            return
        if asset.kind != "video":
            QMessageBox.information(self, "Chỉ video", "Chỉ thêm clip video vào ghép.")
            return
        items = self.ctx.extras.setdefault("compose_items", [])
        if asset.id not in items:
            items.append(asset.id)
        self.status.setText("Đã thêm vào danh sách ghép. Mở trang Ghép video.")
        self._goto("compose")

    def _goto(self, key: str) -> None:
        window = self.window()
        if hasattr(window, "goto_page"):
            window.goto_page(key)  # type: ignore[attr-defined]

    def _delete(self) -> None:
        asset = self._selected()
        if asset is None:
            return
        if QMessageBox.question(self, "Xóa asset", "Xóa asset khỏi thư viện và đĩa?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.ctx.services.assets.delete(asset.id)  # type: ignore[union-attr]
            self.reload()
        except StudioError as exc:
            show_error(self, exc)
