"""Âm thanh: import nhạc/SFX và ghi nhận quyền sử dụng có bằng chứng."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy import select

from ...domain.errors import StudioError
from ...infrastructure.db.models import Asset, AudioRights
from ..context import AppContext
from ..components import GuidancePanel
from .common import AssetPicker, show_error


class AudioPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        layout = QVBoxLayout(self)
        title = QLabel("Âm thanh")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(GuidancePanel(
            "Hướng dẫn Âm thanh",
            "Import nhạc/SFX bạn có quyền sử dụng. Ghi rõ nguồn/license và duyệt (APPROVED) trước khi trộn vào video. "
            "Mặc định video không có nhạc. Không tách nhạc từ video nếu chưa chứng minh quyền.",
            action_text="Mở Ghép video",
            action=lambda: self.window().goto_page("compose") if hasattr(self.window(), "goto_page") else None,
        ))
        sub = QLabel(
            "Chỉ dùng nhạc/SFX bạn có quyền. Không tự tải nhạc từ mạng. Mặc định video không có nhạc nền."
        )
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        box = QGroupBox("Thêm audio có quyền")
        form = QFormLayout(box)
        self.picker = AssetPicker(ctx, kinds=("audio",), label="Tệp audio")
        self.title_edit = QLineEdit()
        self.artist_edit = QLineEdit()
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("https://… (nguồn chính thức)")
        self.license_edit = QLineEdit()
        self.license_edit.setPlaceholderText("VD: YouTube Audio Library – attribution required")
        self.attribution_edit = QLineEdit()
        self.status_combo = QComboBox()
        self.status_combo.addItems(["UNVERIFIED", "APPROVED", "REJECTED", "EXPIRED"])
        save = QPushButton("Lưu quyền sử dụng")
        save.clicked.connect(self._save)
        form.addRow("Tệp", self.picker)
        form.addRow("Tên bài", self.title_edit)
        form.addRow("Nghệ sĩ", self.artist_edit)
        form.addRow("Nguồn", self.source_edit)
        form.addRow("License", self.license_edit)
        form.addRow("Attribution", self.attribution_edit)
        form.addRow("Trạng thái", self.status_combo)
        form.addRow("", save)
        layout.addWidget(box)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Tệp", "Tên", "License", "Trạng thái", "Attribution"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def on_shown(self) -> None:
        self.reload()

    def reload(self) -> None:
        if self.ctx.services is None:
            return
        with self.ctx.db.session() as session:
            rows = list(
                session.execute(
                    select(Asset, AudioRights)
                    .join(AudioRights, AudioRights.asset_id == Asset.id, isouter=True)
                    .where(Asset.kind == "audio", Asset.deleted_at.is_(None))
                    .order_by(Asset.created_at.desc())
                )
            )
        self.table.setRowCount(len(rows))
        for i, (asset, rights) in enumerate(rows):
            values = [
                Path(asset.relative_path).name,
                rights.title if rights else "",
                rights.license_type if rights else "",
                rights.status if rights else "UNVERIFIED",
                rights.attribution if rights else "",
            ]
            for col, value in enumerate(values):
                self.table.setItem(i, col, QTableWidgetItem(str(value or "")))

    def _save(self) -> None:
        asset_id = self.picker.asset_id()
        if not asset_id:
            self.status.setText("Chọn tệp audio trước.")
            return
        try:
            with self.ctx.db.session() as session:
                session.add(
                    AudioRights(
                        asset_id=asset_id,
                        source_url=self.source_edit.text().strip() or None,
                        title=self.title_edit.text().strip() or None,
                        artist=self.artist_edit.text().strip() or None,
                        license_type=self.license_edit.text().strip() or None,
                        attribution=self.attribution_edit.text().strip() or None,
                        status=self.status_combo.currentText(),
                    )
                )
        except StudioError as exc:
            show_error(self, exc)
            return
        self.status.setText("Đã lưu thông tin quyền. Chỉ track APPROVED mới được trộn vào video.")
        self.reload()
