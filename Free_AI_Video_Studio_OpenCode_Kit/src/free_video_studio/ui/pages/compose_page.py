"""Ghép video: ordered clips, trim, narration/music, real FFmpeg render."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...application.assembly import AssemblyItemInput, AssemblyOptions
from ...domain.errors import StudioError
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async
from ..components import GuidancePanel
from .common import format_ms, open_path


@dataclass
class _Item:
    asset_id: str
    in_ms: int = 0
    out_ms: int | None = None


class ComposePage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.items: list[_Item] = []
        self._last_dir = None
        layout = QVBoxLayout(self)
        title = QLabel("Ghép video")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(GuidancePanel(
            "Hướng dẫn Ghép video (FFmpeg, không cần AI)",
            "Thêm clip từ Thư viện > sắp xếp thứ tự > đặt thời lượng/cắt nếu cần > chọn nhạc/giọng (tùy chọn) > bấm Render/Export. "
            "Kết quả xuất MP4 thật bằng FFmpeg. Đây là luồng local, không gọi API trả phí.",
            action_text="Mở Thư viện",
            action=lambda: self.window().goto_page("library") if hasattr(self.window(), "goto_page") else None,
        ))
        sub = QLabel("Sắp thứ tự, trim từng clip, thêm giọng đọc/nhạc đã duyệt, xuất MP4 thật bằng FFmpeg.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._selection_changed)
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        for label, slot in (
            ("Lên", lambda: self._move(-1)),
            ("Xuống", lambda: self._move(1)),
            ("Xóa", self._remove),
            ("Xóa hết", self._clear),
        ):
            btn = QPushButton(label)
            btn.setObjectName("secondary")
            btn.clicked.connect(slot)
            row.addWidget(btn)
        row.addStretch(1)
        layout.addLayout(row)

        trim = QGroupBox("Trim clip đang chọn")
        trim_form = QFormLayout(trim)
        self.in_ms = QSpinBox()
        self.in_ms.setRange(0, 3_600_000)
        self.in_ms.setSuffix(" ms")
        self.out_ms = QSpinBox()
        self.out_ms.setRange(0, 3_600_000)
        self.out_ms.setSuffix(" ms (0 = hết clip)")
        apply_trim = QPushButton("Áp dụng trim")
        apply_trim.clicked.connect(self._apply_trim)
        trim_form.addRow("Bắt đầu", self.in_ms)
        trim_form.addRow("Kết thúc", self.out_ms)
        trim_form.addRow("", apply_trim)
        layout.addWidget(trim)

        audio = QGroupBox("Âm thanh")
        audio_form = QFormLayout(audio)
        self.narration = QComboBox()
        self.music = QComboBox()
        self.music_rights = QCheckBox("Tôi đã xác minh quyền sử dụng nhạc")
        audio_form.addRow("Giọng đọc (một track)", self.narration)
        audio_form.addRow("Nhạc nền", self.music)
        audio_form.addRow("", self.music_rights)
        layout.addWidget(audio)

        export = QGroupBox("Xuất")
        export_form = QFormLayout(export)
        self.width = QSpinBox()
        self.width.setRange(2, 7680)
        self.width.setValue(1080)
        self.height = QSpinBox()
        self.height.setRange(2, 7680)
        self.height.setValue(1920)
        self.fps = QSpinBox()
        self.fps.setRange(1, 60)
        self.fps.setValue(30)
        export_form.addRow("Rộng", self.width)
        export_form.addRow("Cao", self.height)
        export_form.addRow("FPS", self.fps)
        layout.addWidget(export)

        actions = QHBoxLayout()
        self.render_btn = QPushButton("Ghép và xuất MP4")
        self.render_btn.clicked.connect(self._render)
        actions.addWidget(self.render_btn)
        self.open_btn = QPushButton("Mở thư mục kết quả")
        self.open_btn.setObjectName("secondary")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(lambda: open_path(self._last_dir) if self._last_dir else None)
        actions.addWidget(self.open_btn)
        actions.addStretch(1)
        layout.addLayout(actions)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def on_shown(self) -> None:
        new_ids = self.ctx.extras.pop("compose_items", [])
        for asset_id in new_ids:
            if all(i.asset_id != asset_id for i in self.items):
                self.items.append(_Item(asset_id=asset_id))
        self._reload_list()
        self._reload_audio()

    def _reload_audio(self) -> None:
        if self.ctx.services is None:
            return
        self.narration.clear()
        self.narration.addItem("Không", None)
        self.music.clear()
        self.music.addItem("Không", None)
        for asset in self.ctx.services.assets.list_assets(kind="audio"):
            label = f"{asset.duration_ms or 0} ms – {asset.relative_path.split('/')[-1]}"
            self.narration.addItem(label, asset.id)
            self.music.addItem(label, asset.id)

    def _reload_list(self) -> None:
        current = self.list.currentRow()
        self.list.clear()
        for idx, item in enumerate(self.items):
            try:
                asset = self.ctx.services.assets.get(item.asset_id)  # type: ignore[union-attr]
                label = f"{idx + 1}. {asset.relative_path.split('/')[-1]} ({format_ms(asset.duration_ms)})"
            except StudioError:
                label = f"{idx + 1}. {item.asset_id} (MISSING)"
            if item.in_ms or item.out_ms:
                label += f"  trim {item.in_ms}–{item.out_ms or 'end'}"
            self.list.addItem(QListWidgetItem(label))
        if 0 <= current < self.list.count():
            self.list.setCurrentRow(current)

    def _selection_changed(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self.items):
            item = self.items[row]
            self.in_ms.setValue(item.in_ms)
            self.out_ms.setValue(item.out_ms or 0)

    def _apply_trim(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self.items):
            self.items[row].in_ms = self.in_ms.value()
            self.items[row].out_ms = self.out_ms.value() or None
            self._reload_list()

    def _move(self, delta: int) -> None:
        row = self.list.currentRow()
        target = row + delta
        if 0 <= row < len(self.items) and 0 <= target < len(self.items):
            self.items[row], self.items[target] = self.items[target], self.items[row]
            self._reload_list()
            self.list.setCurrentRow(target)

    def _remove(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self.items):
            del self.items[row]
            self._reload_list()

    def _clear(self) -> None:
        self.items.clear()
        self._reload_list()

    def _render(self) -> None:
        if not self.items:
            QMessageBox.information(self, "Chưa có clip", "Thêm clip từ Thư viện trước.")
            return
        self.render_btn.setEnabled(False)
        self.status.setText("Đang ghép bằng FFmpeg…")
        options = AssemblyOptions(
            width=self.width.value(),
            height=self.height.value(),
            fps=self.fps.value(),
            narration_asset_id=self.narration.currentData(),
            music_asset_id=self.music.currentData(),
            music_rights_approved=self.music_rights.isChecked(),
        )
        inputs = [
            AssemblyItemInput(asset_id=i.asset_id, in_ms=i.in_ms, out_ms=i.out_ms)
            for i in self.items
        ]

        def done(result) -> None:
            self.render_btn.setEnabled(True)
            self._last_dir = result.final_asset.absolute_path.parent
            self.open_btn.setEnabled(True)
            self.status.setText(
                f"Xong: {result.final_asset.relative_path} – {format_ms(result.duration_ms)} "
                f"({result.info.width}x{result.info.height}). Manifest: {result.manifest_path.name}"
            )

        def failed(msg: str) -> None:
            self.render_btn.setEnabled(True)
            self.status.setText(f"Lỗi: {msg}")

        run_async(
            self.ctx.services.assembly.render,  # type: ignore[union-attr]
            inputs,
            options,
            on_result=safe_callback(self, done),
            on_error=safe_callback(self, failed),
        )
