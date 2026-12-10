"""Dự án: import project JSON, danh sách cảnh, sửa prompt, chạy DAG, xuất."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...domain.errors import StudioError
from ...domain.models import VisualMode
from ...domain.project import ProjectInput
from ...domain.scene import SceneInput
from ..context import AppContext
from ..components import GuidancePanel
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
        layout.addWidget(GuidancePanel(
            "Hướng dẫn Dự án",
            "Tạo dự án mới hoặc import JSON project. Mỗi dự án có nhiều cảnh (scene). "
            "Sửa prompt sẽ tạo revision; app tự xử lý task liên quan. Bấm chạy để tạo theo pipeline. "
            "Cần cấu hình AI Engine cho các bước tạo AI.",
            action_text="Mở Hướng dẫn",
            action=lambda: self.window().goto_page("guide") if hasattr(self.window(), "goto_page") else None,
        ))
        sub = QLabel(
            "Import project JSON (schema V3), xem cảnh, sửa prompt, chạy toàn bộ DAG rồi xuất bundle MP4 + manifest."
        )
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        layout.addWidget(sub)
        self.guidance = GuidancePanel(
            "Tạo một dự án để bắt đầu",
            "Tạo dự án với prompt để app tự tạo ảnh (cần cấu hình workflow AI), hoặc import project JSON đã có.",
        )
        layout.addWidget(self.guidance)
        row = QHBoxLayout()
        self.project_combo = QComboBox()
        self.project_combo.currentIndexChanged.connect(self._show_project)
        row.addWidget(self.project_combo, 1)
        create_btn = QPushButton("Tạo dự án")
        create_btn.clicked.connect(self._create_project)
        row.addWidget(create_btn)
        import_btn = QPushButton("Import JSON…")
        import_btn.clicked.connect(self._import)
        row.addWidget(import_btn)
        self.run_btn = QPushButton("Chạy toàn bộ")
        self.run_btn.clicked.connect(self._enqueue)
        self.run_btn.setEnabled(False)
        row.addWidget(self.run_btn)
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
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table, 1)
        edit_row = QHBoxLayout()
        self.prompt_edit = QTextEdit()
        self.prompt_edit.setPlaceholderText("Prompt cảnh đang chọn…")
        self.prompt_edit.setMaximumHeight(96)
        edit_row.addWidget(self.prompt_edit, 1)
        self.save_prompt_btn = QPushButton("Lưu prompt (tạo revision)")
        self.save_prompt_btn.setEnabled(False)
        self.save_prompt_btn.clicked.connect(self._save_prompt)
        edit_row.addWidget(self.save_prompt_btn)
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
            self.table.clearSelection()
            self.table.setRowCount(0)
            self.state_label.setText("Chưa có dự án.")
            self.guidance.set_content(
                "Tạo một dự án để bắt đầu",
                "Tạo dự án với prompt để app tự tạo ảnh (cần cấu hình workflow AI), hoặc import project JSON đã có.",
            )
            self.run_btn.setEnabled(False)
            self.save_prompt_btn.setEnabled(False)
            self.prompt_edit.clear()
            return
        self.run_btn.setEnabled(True)
        self.guidance.set_content(
            "Dự án đã mở",
            "Chọn cảnh để sửa prompt. Cảnh mới mặc định tự tạo ảnh từ prompt; cần workflow AI tương thích để chạy.",
        )
        self.state_label.setText(f"Trạng thái: {project.state} – revision {project.revision}")
        scenes = project.input.ordered_scenes()
        self.table.clearSelection()
        self.table.setRowCount(len(scenes))
        for row, scene in enumerate(scenes):
            name = (scene.settings_json or {}).get("display_name", f"Cảnh {row + 1}")
            for col, value in enumerate([name, scene.mode.value, scene.prompt, "–"]):
                item = QTableWidgetItem(str(value))
                if col == 2:
                    item.setToolTip(scene.prompt)
                self.table.setItem(row, col, item)
        if scenes:
            self.table.selectRow(0)

    def _selection_changed(self) -> None:
        project = self._current()
        row = self.table.currentRow()
        if project is None or not 0 <= row < len(project.input.scenes):
            self.save_prompt_btn.setEnabled(False)
            return
        self.save_prompt_btn.setEnabled(True)
        self.prompt_edit.setPlainText(project.input.ordered_scenes()[row].prompt)

    def _create_project(self) -> None:
        dialog = QDialog(self)
        dialog.setObjectName("createProjectDialog")
        dialog.setWindowTitle("Tạo dự án")
        dialog.setMinimumWidth(460)
        form = QFormLayout(dialog)
        title = QLineEdit()
        title.setObjectName("projectTitleInput")
        title.setPlaceholderText("Ví dụ: Video giới thiệu sản phẩm")
        prompt = QTextEdit()
        prompt.setObjectName("scenePromptInput")
        prompt.setPlaceholderText("Mô tả cảnh đầu tiên…")
        prompt.setMinimumHeight(100)
        form.addRow("Tên dự án", title)
        form.addRow("Prompt cảnh đầu tiên", prompt)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.setObjectName("createProjectButtons")
        create_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if create_button is not None:
            create_button.setText("Tạo")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if not title.text().strip() or not prompt.toPlainText().strip():
            QMessageBox.information(
                self, "Thiếu thông tin", "Nhập tên dự án và prompt cho cảnh đầu tiên."
            )
            return
        try:
            project = ProjectInput(
                title=title.text().strip(),
                scenes=[SceneInput(mode=VisualMode.AUTO_I2V, prompt=prompt.toPlainText())],
            )
            dto = self.ctx.services.projects.create(project)  # type: ignore[union-attr]
        except (StudioError, ValueError) as exc:
            show_error(self, exc)
            return
        self.status.setText(f"Đã tạo dự án “{dto.title}” với một cảnh nháp.")
        self._reload_projects(select_id=dto.id)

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
        new_prompt = self.prompt_edit.toPlainText().strip()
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
