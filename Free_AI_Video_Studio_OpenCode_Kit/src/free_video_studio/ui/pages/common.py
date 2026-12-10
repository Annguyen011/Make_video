"""Shared UI building blocks for pages."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...domain.errors import StudioError
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async

KIND_FILTERS = {
    "image": "Ảnh (*.png *.jpg *.jpeg *.webp)",
    "video": "Video (*.mp4 *.webm *.mov *.mkv *.m4v)",
    "audio": "Audio (*.wav *.mp3 *.m4a *.flac *.ogg *.aac)",
    "media": "Media (*.png *.jpg *.jpeg *.webp *.mp4 *.webm *.mov *.mkv *.wav *.mp3 *.m4a *.flac)",
}


def format_ms(ms: int | None) -> str:
    if not ms:
        return "–"
    seconds = ms / 1000
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, rest = divmod(int(seconds), 60)
    return f"{minutes}m{rest:02d}s"


def open_path(path: Path | str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


def page_title(text: str, subtitle: str | None = None) -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    title = QLabel(text)
    title.setObjectName("pageTitle")
    layout.addWidget(title)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        layout.addWidget(sub)
    return box


def show_error(parent: QWidget, exc: Exception) -> None:
    if isinstance(exc, StudioError):
        text = exc.message_vi
        if exc.next_action:
            text += f"\n\nGợi ý: {exc.next_action}"
        QMessageBox.warning(parent, f"Lỗi ({exc.code.value})", text)
    else:
        QMessageBox.critical(parent, "Lỗi không mong đợi", f"{exc.__class__.__name__}: {exc}")


class AssetPicker(QWidget):
    """Pick one media file, import it into the asset store, show a preview."""

    changed = Signal()

    def __init__(
        self,
        ctx: AppContext,
        *,
        kinds: tuple[str, ...] = ("image",),
        label: str = "Tệp",
    ) -> None:
        super().__init__()
        self.ctx = ctx
        self.kinds = kinds
        self._asset_id: str | None = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.preview: QLabel | None = None
        if "image" in kinds:
            self.preview = QLabel("Ảnh")
            self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.preview.setFixedSize(52, 44)
            self.preview.setStyleSheet(
                "background:#101116;border:1px solid #2c3038;border-radius:6px;"
            )
            layout.addWidget(self.preview)
        self.name = QLabel("Chưa chọn")
        self.name.setMinimumWidth(0)
        self.name.setWordWrap(True)
        layout.addWidget(self.name, 1)
        self.choose = QPushButton("Chọn…")
        if "image" in kinds:
            self.choose.setText("Chọn ảnh…")
        elif "video" in kinds:
            self.choose.setText("Chọn video…")
        self.choose.clicked.connect(self._choose)
        layout.addWidget(self.choose)
        self.clear = QPushButton("Xóa")
        self.clear.setObjectName("secondary")
        self.clear.clicked.connect(self._clear)
        layout.addWidget(self.clear)
        self.setToolTip(label)

    def asset_id(self) -> str | None:
        return self._asset_id

    def set_asset_id(self, asset_id: str | None) -> None:
        self._asset_id = asset_id
        if asset_id is None:
            self.name.setText("Chưa chọn")
            if self.preview is not None:
                self.preview.setPixmap(QPixmap())
                self.preview.setText("Ảnh")
                self.preview.setToolTip("")
        else:
            try:
                asset = self.ctx.services.assets.get(asset_id)  # type: ignore[union-attr]
                display_name = str(
                    asset.origin_meta.get("original_filename")
                    or Path(asset.relative_path).name
                )
                self.name.setText(display_name)
                self.name.setToolTip(asset.relative_path)
                if self.preview is not None and asset.kind == "image":
                    self._show_image_preview(asset.absolute_path)
            except StudioError:
                self.name.setText(asset_id)
                if self.preview is not None:
                    self.preview.setPixmap(QPixmap())
                    self.preview.setText("Thiếu ảnh")
        self.changed.emit()

    def _show_image_preview(self, path: Path) -> None:
        if self.preview is None:
            return
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self.preview.setPixmap(QPixmap())
            self.preview.setText("Không xem được")
            return
        self.preview.setText("")
        self.preview.setPixmap(
            pixmap.scaled(
                self.preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _clear(self) -> None:
        self.set_asset_id(None)

    def _choose(self) -> None:
        filt = ";;".join(KIND_FILTERS.get(k, KIND_FILTERS["media"]) for k in self.kinds)
        path, _ = QFileDialog.getOpenFileName(self, "Chọn tệp", "", filt)
        if not path:
            return
        self.choose.setEnabled(False)

        def done(asset) -> None:
            self.choose.setEnabled(True)
            if asset.kind not in self.kinds:
                QMessageBox.warning(
                    self, "Sai loại tệp", f"Cần {', '.join(self.kinds)}, nhận được {asset.kind}."
                )
                return
            self.set_asset_id(asset.id)

        def failed(msg: str) -> None:
            self.choose.setEnabled(True)
            QMessageBox.warning(self, "Không import được", msg)

        run_async(
            self.ctx.services.assets.import_file,  # type: ignore[union-attr]
            Path(path),
            on_result=safe_callback(self, done),
            on_error=safe_callback(self, failed),
        )


class ImagePreview(QLabel):
    def __init__(self, text: str = "Chưa có") -> None:
        super().__init__(text)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(220, 160)
        self.setStyleSheet("background:#101116;border:1px solid #2c3038;border-radius:8px;")
        self.setWordWrap(True)

    def show_path(self, path: Path | None) -> None:
        if path is None or not Path(path).is_file():
            self.setText("Chưa có")
            self.setPixmap(QPixmap())
            return
        pix = QPixmap(str(path))
        if pix.isNull():
            self.setText(Path(path).name)
            return
        self.setPixmap(
            pix.scaled(
                self.width(),
                self.height(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
