"""Settings page: workspace, tools, theme and retention."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...infrastructure.db.repositories import get_setting, set_setting
from ..context import AppContext


class SettingsPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        layout = QVBoxLayout(self)
        title = QLabel("Cài đặt")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        box = QGroupBox("Chung")
        form = QFormLayout(box)
        self.workspace_label = QLabel(str(ctx.config.workspace_dir))
        self.workspace_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        form.addRow("Thư mục dữ liệu", self.workspace_label)
        self.theme = QComboBox()
        self.theme.addItem("Tối", "dark")
        self.theme.addItem("Sáng", "light")
        self.theme.addItem("Theo giao diện hệ thống", "system")
        form.addRow("Giao diện", self.theme)
        self.ffmpeg_edit = QLineEdit(ctx.config.ffmpeg_path)
        form.addRow("FFmpeg", self.ffmpeg_edit)
        self.ffprobe_edit = QLineEdit(ctx.config.ffprobe_path)
        form.addRow("ffprobe", self.ffprobe_edit)
        self.log_retention = QLineEdit("5")
        form.addRow("Giữ log (số bản)", self.log_retention)
        layout.addWidget(box)

        policy = QGroupBox("Chính sách cố định")
        policy_layout = QVBoxLayout(policy)
        policy_label = QLabel(
            "FREE_ONLY luôn bật: không gọi API tính phí, không yêu cầu thẻ, không vượt quota. "
            "Không tự động tải model lớn hay upload dữ liệu ra ngoài khi chưa được bạn đồng ý.\n\n"
            "Để tạo video AI thật (T2V/I2V/V2V): cài ComfyUI + model đã xác minh, rồi kết nối trong AI Models.\n"
            "Không có ComfyUI: dùng Ảnh → Video (local FFmpeg) hoặc import clip rồi Ghép video."
        )
        policy_label.setWordWrap(True)
        policy_layout.addWidget(policy_label)
        layout.addWidget(policy)

        row = QHBoxLayout()
        save = QPushButton("Lưu cài đặt")
        save.clicked.connect(self.save)
        row.addWidget(save)
        row.addStretch(1)
        layout.addLayout(row)

        self.note = QLabel("")
        self.note.setObjectName("muted")
        layout.addWidget(self.note)
        layout.addStretch(1)
        self._load()

    def _load(self) -> None:
        with self.ctx.db.session() as session:
            theme = str(get_setting(session, "theme", "dark"))
            theme_index = self.theme.findData(theme)
            self.theme.setCurrentIndex(theme_index if theme_index >= 0 else 0)
            self.ffmpeg_edit.setText(str(get_setting(session, "ffmpeg_path", self.ctx.config.ffmpeg_path)))
            self.ffprobe_edit.setText(str(get_setting(session, "ffprobe_path", self.ctx.config.ffprobe_path)))
            self.log_retention.setText(str(get_setting(session, "log_retention", 5)))

    def save(self) -> None:
        with self.ctx.db.session() as session:
            set_setting(session, "theme", self.theme.currentData())
            set_setting(session, "ffmpeg_path", self.ffmpeg_edit.text().strip() or "ffmpeg")
            set_setting(session, "ffprobe_path", self.ffprobe_edit.text().strip() or "ffprobe")
            try:
                retention = max(1, int(self.log_retention.text()))
            except ValueError:
                retention = 5
            set_setting(session, "log_retention", retention)
        apply_theme = self.ctx.extras.get("apply_theme")
        if callable(apply_theme):
            apply_theme(str(self.theme.currentData()))
        self.note.setText("Đã lưu cài đặt và áp dụng giao diện ngay.")
