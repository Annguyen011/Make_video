"""Onboarding wizard — first-launch setup dialog.

Lightweight, skippable, settings-persisted. Steps:
  1. Welcome
  2. Workspace directory
  3. Theme
  4. Voicebox (optional local TTS)
  5. FFmpeg check
  6. Done
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..context import AppContext
from ..design_system import apply_theme, tokens_for
from ...infrastructure.db.repositories import get_setting, set_setting


class OnboardingWizard(QDialog):
    def __init__(self, ctx: AppContext, parent=None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Làm quen với Make_video")
        self.setModal(True)
        self.resize(560, 420)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        self._step = 0
        self._steps = [
            self._step_welcome,
            self._step_workspace,
            self._step_theme,
            self._step_voicebox,
            self._step_ffmpeg,
            self._step_done,
        ]

        self._stack = QVBoxLayout(self)
        self._stack.setContentsMargins(24, 24, 24, 24)
        self._stack.setSpacing(16)

        self._content = QWidget()
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(12)
        self._stack.addWidget(self._content, 1)

        self._nav = QHBoxLayout()
        self._nav.setContentsMargins(0, 0, 0, 0)
        self._nav.setSpacing(8)
        self._btn_back = QPushButton("← Quay lại")
        self._btn_back.setObjectName("secondary")
        self._btn_back.clicked.connect(self._prev)
        self._btn_next = QPushButton("Tiếp →")
        self._btn_next.setObjectName("primary")
        self._btn_next.clicked.connect(self._next)
        self._btn_skip = QPushButton("Bỏ qua toàn bộ")
        self._btn_skip.setObjectName("secondary")
        self._btn_skip.clicked.connect(self._skip)
        self._nav.addWidget(self._btn_back)
        self._nav.addStretch(1)
        self._nav.addWidget(self._btn_skip)
        self._nav.addWidget(self._btn_next)
        self._stack.addLayout(self._nav)

        self._render_step()

    # ---- Step rendering ----

    def _clear_content(self) -> None:
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _render_step(self) -> None:
        self._clear_content()
        step = self._steps[self._step]
        step()

        total = len(self._steps)
        self._btn_back.setVisible(self._step > 0)
        self._btn_next.setVisible(self._step < total - 1)
        if self._step == total - 1:
            self._btn_next.setText("Hoàn tất")
        else:
            self._btn_next.setText("Tiếp →")
        self._btn_skip.setVisible(self._step < total - 1)

    def _next(self) -> None:
        if self._step < len(self._steps) - 1:
            self._step += 1
            self._render_step()

    def _prev(self) -> None:
        if self._step > 0:
            self._step -= 1
            self._render_step()

    def _skip(self) -> None:
        self._save_and_accept()

    def _save_and_accept(self) -> None:
        from PySide6.QtWidgets import QApplication

        apply = self.ctx.extras.get("apply_theme")
        if callable(apply):
            apply(self._selected_theme)
        else:
            apply_theme(QApplication.instance(), self._selected_theme)
        with self.ctx.db.session() as session:
            set_setting(session, "onboarded", "1")
            set_setting(session, "theme", self._selected_theme)
            set_setting(
                session, "voicebox_auto_start", "1" if self._enable_voicebox.isChecked() else "0"
            )
        self.accept()

    # ---- Individual steps ----

    def _step_welcome(self) -> None:
        t = tokens_for("dark")
        title = QLabel("Chào mừng đến với Make_video")
        title.setObjectName("pageTitle")
        title.setStyleSheet(f"color: {t.information}; font-size: 22px; font-weight: 700;")
        body = QLabel(
            "Phần mềm tạo video AI miễn phí, chạy cục bộ trên máy bạn. "
            "Không gọi API trả phí, không upload dữ liệu ra ngoài. "
            "Hướng dẫn nhanh dưới đây giúp bạn thiết lập làm việc trong 1 phút."
        )
        body.setWordWrap(True)
        body.setStyleSheet(f"color: {t.secondary_text}; font-size: 13px; line-height: 1.5;")
        self._content_layout.addWidget(title)
        self._content_layout.addWidget(body)
        self._content_layout.addStretch(1)

    def _step_workspace(self) -> None:
        t = tokens_for("dark")
        title = QLabel("Thư mục làm việc")
        title.setObjectName("sectionTitle")
        title.setStyleSheet(f"color: {t.text}; font-size: 15px; font-weight: 700;")
        desc = QLabel(
            "Chọn thư mục lưu dự án, tài nguyên và kết xuất. Mặc định là ~/MakeVideoWorkspace."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {t.secondary_text}; font-size: 13px;")
        row = QHBoxLayout()
        self._workspace_edit = QLabel(str(self.ctx.layout.root))
        self._workspace_edit.setStyleSheet(
            f"background: {t.input}; color: {t.text}; border: 1px solid {t.border}; "
            f"border-radius: 4px; padding: 6px 10px; font-size: 12px;"
        )
        self._workspace_edit.setWordWrap(True)
        pick = QPushButton("Chọn thư mục…")
        pick.clicked.connect(self._pick_workspace)
        row.addWidget(self._workspace_edit, 1)
        row.addWidget(pick)
        self._content_layout.addWidget(title)
        self._content_layout.addWidget(desc)
        self._content_layout.addLayout(row)
        self._content_layout.addStretch(1)

    def _pick_workspace(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục làm việc", str(self.ctx.layout.root))
        if d:
            self._workspace_edit.setText(d)
            self.ctx.layout.root = Path(d)

    def _step_theme(self) -> None:
        t = tokens_for("dark")
        title = QLabel("Giao diện")
        title.setObjectName("sectionTitle")
        title.setStyleSheet(f"color: {t.text}; font-size: 15px; font-weight: 700;")
        desc = QLabel("Chọn màu nền cho ứng dụng. Có thể thay đổi sau trong Cài đặt.")
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {t.secondary_text}; font-size: 13px;")
        self._theme_dark = QPushButton("Tối (VS Code Dark)")
        self._theme_dark.setObjectName("primary")
        self._theme_dark.setCheckable(True)
        self._theme_dark.setChecked(True)
        self._theme_light = QPushButton("Sáng")
        self._theme_light.setCheckable(True)
        self._theme_light.setChecked(False)
        for b in (self._theme_dark, self._theme_light):
            b.clicked.connect(self._on_theme_toggle)
        row = QHBoxLayout()
        row.addWidget(self._theme_dark)
        row.addWidget(self._theme_light)
        row.addStretch(1)
        self._content_layout.addWidget(title)
        self._content_layout.addWidget(desc)
        self._content_layout.addLayout(row)
        self._content_layout.addStretch(1)
        self._selected_theme = "dark"

    def _on_theme_toggle(self) -> None:
        self._theme_dark.setChecked(self.sender() is self._theme_dark)
        self._theme_light.setChecked(self.sender() is self._theme_light)
        self._selected_theme = "dark" if self._theme_dark.isChecked() else "light"

    def _step_voicebox(self) -> None:
        t = tokens_for("dark")
        title = QLabel("Voicebox (TTS cục bộ, tùy chọn)")
        title.setObjectName("sectionTitle")
        title.setStyleSheet(f"color: {t.text}; font-size: 15px; font-weight: 700;")
        desc = QLabel(
            "Voicebox cung cấp giọng đọc tiếng Việt cục bộ miễn phí. "
            "Có thể bỏ qua và cấu hình sau trong trang Voice Studio."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {t.secondary_text}; font-size: 13px;")
        self._enable_voicebox = QCheckBox("Tự động cài và khởi động Voicebox khi mở ứng dụng")
        self._enable_voicebox.setChecked(True)
        self._content_layout.addWidget(title)
        self._content_layout.addWidget(desc)
        self._content_layout.addWidget(self._enable_voicebox)
        self._content_layout.addStretch(1)

    def _step_ffmpeg(self) -> None:
        t = tokens_for("dark")
        title = QLabel("Kiểm tra FFmpeg")
        title.setObjectName("sectionTitle")
        title.setStyleSheet(f"color: {t.text}; font-size: 15px; font-weight: 700;")
        import shutil

        ffmpeg_path = shutil.which("ffmpeg")
        ffprobe_path = shutil.which("ffprobe")
        ok = bool(ffmpeg_path and ffprobe_path)
        status_text = (
            f"Đã tìm thấy FFmpeg ({ffmpeg_path}) và ffprobe ({ffprobe_path})."
            if ok
            else "Không tìm thấy FFmpeg/ffprobe. Video xuất sẽ bị hạn chế."
        )
        status = QLabel(status_text)
        status.setWordWrap(True)
        status.setStyleSheet(f"color: {t.status_ok if ok else t.status_error}; font-size: 13px; font-weight: 700;")
        self._content_layout.addWidget(title)
        self._content_layout.addWidget(status)
        self._content_layout.addStretch(1)

    def _step_done(self) -> None:
        t = tokens_for("dark")
        title = QLabel("Hoàn tất thiết lập")
        title.setObjectName("pageTitle")
        title.setStyleSheet(f"color: {t.status_ok}; font-size: 22px; font-weight: 700;")
        body = QLabel(
            "Bạn đã sẵn sàng tạo video. Truy cập 'Tạo video AI' để bắt đầu, "
            "hoặc 'Hướng dẫn' (F1) để xem hướng dẫn chi tiết."
        )
        body.setWordWrap(True)
        body.setStyleSheet(f"color: {t.secondary_text}; font-size: 13px; line-height: 1.5;")
        self._content_layout.addWidget(title)
        self._content_layout.addWidget(body)
        self._content_layout.addStretch(1)
