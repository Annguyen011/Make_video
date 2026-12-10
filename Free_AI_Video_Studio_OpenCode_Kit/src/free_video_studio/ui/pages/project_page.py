"""Dự án: import project JSON, danh sách cảnh, sửa prompt, chạy DAG, xuất."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...domain.errors import StudioError
from ..context import AppContext
from .common import open_path, show_error


class ProjectPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._projects = []
        layout = QVBoxLayout(self)
        title = QLabel("Dự án")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        sub = QLabel(
            "Import project JSON (schema V3), xem cảnh, sửa prompt, chạy toàn bộ DAG rồi xuất bundle MP4 + manifest."
        )
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        layout.addWidget(sub)
        row = QHBoxLayout()
        self.project_combo = QComboBox()
        self.project_combo.currentIndexChanged.connect(self._show_project)
        row.addWidget(self.project_combo, 1)
        import_btn = QPushButton("Import JSON…")
        import_btn.clicked.connect(self._import)
        row.addWidget(import_btn)
        run_btn = QPushButton("Chạy toàn bộ")
        run_btn.clicked.connect(self._enqueue)
        row.addWidget(run_btn)
        open_btn = QPushButton("Mở thư mục xuất")
        open_btn.setObjectName("secondary")
        open_btn.clicked.connect(lambda: open_path(self.ctx.layout.root / "exports"))
        row.addWidget(open_btn)
        layout.addLayout(row)
        self.state_label = QLabel("")
        self.state_label.setObjectName("muted")
        layout.addWidget(self.state_label)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["#", "Mode", "Prompt", "Trạng thái"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        edit_row = QHBoxLayout()
        self.prompt_edit = QLineEdit()
        self.prompt_edit.setPlaceholderText("Prompt cảnh đang chọn…")
        edit_row.addWidget(self.prompt_edit, 1)
        save_btn = QPushButton("Lưu prompt (tạo revision)")
        save_btn.clicked.connect(self._save_prompt)
        edit_row.addWidget(save_btn)
        layout.addLayout(edit_row)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def on_shown(self) -> None:
        self._reload_projects()

    def _reload_projects(self, select_id: str | None = None) -> None:
        if self.ctx.services is None:
            return
        self._projects = self.ctx.services.projects.list_projects()
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        for p in self._projects:
            self.project_combo.addItem(f"{p.title} (rev {p.revision}, {p.state})", p.id)
        if select_id:
            idx = next(
                (i for i, p in enumerate(self._projects) if p.id == select_id), 0
            )
            self.project_combo.setCurrentIndex(idx)
        self.project_combo.blockSignals(False)
        self._show_project()

    def _current(self):
        idx = self.project_combo.currentIndex()
        if 0 <= idx < len(self._projects):
            return self._projects[idx]
        return None

    def _show_project(self) -> None:
        project = self._current()
        if project is None:
            self.table.setRowCount(0)
            self.state_label.setText("Chưa có dự án. Import JSON để bắt đầu.")
            return
        self.state_label.setText(f"Trạng thái: {project.state} – revision {project.revision}")
        scenes = project.input.ordered_scenes()
        self.table.setRowCount(len(scenes))
        for row, scene in enumerate(scenes):
            name = (scene.settings_json or {}).get("display_name", f"Cảnh {row + 1}")
            for col, value in enumerate([name, scene.mode.value, scene.prompt, "–"]):
                item = QTableWidgetItem(str(value))
                if col == 2:
                    item.setToolTip(scene.prompt)
                self.table.setItem(row, col, item)

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Chọn project JSON", "", "JSON (*.json)")
        if not path:
            return
        root = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa media của project")
        if not root:
            return
        try:
            project = self.ctx.services.projects.import_project_json(Path(path), Path(root))  # type: ignore[union-attr]
            dto = self.ctx.services.projects.create(project)  # type: ignore[union-attr]
        except StudioError as exc:
            show_error(self, exc)
            return
        self.status.setText(f"Đã import dự án {dto.title} với {len(dto.input.scenes)} cảnh.")
        self._reload_projects(select_id=dto.id)

    def _enqueue(self) -> None:
        project = self._current()
        if not project:
            return
        try:
            created = self.ctx.services.projects.enqueue(project.id)  # type: ignore[union-attr]
        except StudioError as exc:
            show_error(self, exc)
            return
        self.status.setText(f"Đã xếp {len(created)} task. Theo dõi ở Hàng đợi.")
        self._reload_projects(select_id=project.id)

    def _save_prompt(self) -> None:
        project = self._current()
        row = self.table.currentRow()
        if not project or row < 0:
            return
        new_prompt = self.prompt_edit.text().strip()
        if not new_prompt:
            QMessageBox.information(self, "Prompt rỗng", "Nhập prompt mới.")
            return
        data = project.input.model_copy(deep=True)
        data.scenes[row].prompt = new_prompt
        try:
            self.ctx.services.projects.update(project.id, data)  # type: ignore[union-attr]
        except StudioError as exc:
            show_error(self, exc)
            return
        self.status.setText("Đã tạo revision mới; task cũ của cảnh bị hủy, output cũ được giữ.")
        self._reload_projects(select_id=project.id)
