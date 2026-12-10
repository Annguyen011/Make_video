"""Hàng loạt: CSV/JSON preview row-by-row then explicit enqueue."""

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
from ..components import GuidancePanel
from .common import show_error


class BatchPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.rows = []
        self._path: Path | None = None
        self._root: Path | None = None
        layout = QVBoxLayout(self)
        title = QLabel("Hàng loạt")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(GuidancePanel(
            "Hướng dẫn Hàng loạt",
            "Chuẩn bị CSV/JSON theo mẫu, chọn file và thư mục media. Bấm Xem trước để kiểm tra từng dòng. "
            "Chỉ dòng hợp lệ mới được chạy. Đường dẫn nguy hiểm (tuyệt đối/../symlink ngoài thư mục) sẽ bị từ chối.",
            action_text="Mở Hướng dẫn",
            action=lambda: self.window().goto_page("guide") if hasattr(self.window(), "goto_page") else None,
        ))
        sub = QLabel(
            "Import CSV V3/legacy hoặc JSON. Mỗi dòng được kiểm tra; chỉ chạy khi bạn xác nhận."
        )
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        layout.addWidget(sub)
        row = QHBoxLayout()
        self.file_label = QLabel("Chưa chọn tệp")
        self.root_label = QLabel("Chưa chọn thư mục media")
        pick_file = QPushButton("Chọn CSV/JSON…")
        pick_file.clicked.connect(self._pick_file)
        pick_root = QPushButton("Chọn thư mục media…")
        pick_root.setObjectName("secondary")
        pick_root.clicked.connect(self._pick_root)
        preview = QPushButton("Xem trước")
        preview.clicked.connect(self._preview)
        run = QPushButton("Chạy các dòng hợp lệ")
        run.clicked.connect(self._run)
        for w in (pick_file, pick_root, preview, run):
            row.addWidget(w)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(self.file_label)
        layout.addWidget(self.root_label)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Dòng", "Tóm tắt", "Lỗi"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def _pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Chọn tệp batch", "", "Batch (*.csv *.json)")
        if path:
            self._path = Path(path)
            self.file_label.setText(f"Tệp: {self._path}")

    def _pick_root(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa media")
        if path:
            self._root = Path(path)
            self.root_label.setText(f"Media: {self._root}")

    def _preview(self) -> None:
        if not self._path or not self._root:
            QMessageBox.information(self, "Thiếu thông tin", "Chọn cả tệp batch và thư mục media.")
            return
        try:
            self.rows = self.ctx.services.batch.preview_file(self._path, self._root)  # type: ignore[union-attr]
        except StudioError as exc:
            show_error(self, exc)
            return
        self.table.setRowCount(len(self.rows))
        for i, row in enumerate(self.rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(row.index + 1)))
            self.table.setItem(i, 1, QTableWidgetItem(row.summary if row.valid else row.parsed.get("scene_name", "")))
            self.table.setItem(i, 2, QTableWidgetItem("" if row.valid else "; ".join(row.errors)))
        valid = sum(1 for r in self.rows if r.valid)
        self.status.setText(f"{valid}/{len(self.rows)} dòng hợp lệ.")

    def _run(self) -> None:
        rows = [r for r in self.rows if r.valid]
        if not rows:
            QMessageBox.information(self, "Chưa có dòng hợp lệ", "Xem trước và sửa lỗi trước khi chạy.")
            return
        if QMessageBox.question(
            self,
            "Xác nhận chạy",
            f"Xếp hàng {len(rows)} dòng hợp lệ? Các dòng lỗi sẽ không được chạy.",
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            result = self.ctx.services.batch.enqueue(self._path.stem if self._path else "Lô", rows)  # type: ignore[union-attr]
        except StudioError as exc:
            show_error(self, exc)
            return
        self.status.setText(f"Đã tạo lô {result.id[:8]} với {len(result.task_ids)} task. Theo dõi ở Hàng đợi.")
