"""Hàng đợi: durable task DAG with real states, cancel/retry, Flow handoff."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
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
from ...domain.models import ACTIVE_TASK_STATES, TaskKind, TaskState
from ..context import AppContext
from ..components import GuidancePanel
from .common import open_path, open_url, show_error

FLOW_URL = "https://labs.google/fx/tools/flow"

KIND_LABELS = {
    TaskKind.PLAN.value: "Lập kế hoạch",
    TaskKind.IMAGE_GEN.value: "Tạo ảnh",
    TaskKind.IMAGE_REVIEW.value: "Duyệt ảnh",
    TaskKind.VIDEO_PREP.value: "Chuẩn bị video",
    TaskKind.VIDEO_GEN.value: "Tạo video",
    TaskKind.FLOW_HANDOFF.value: "Google Flow",
    TaskKind.TTS.value: "Tạo giọng đọc",
    TaskKind.SUBTITLE.value: "Phụ đề",
    TaskKind.COMPOSE.value: "Ghép video",
    TaskKind.QA.value: "Kiểm tra video",
    TaskKind.EXPORT.value: "Xuất video",
}

STATE_LABELS = {
    TaskState.PENDING.value: "Chưa xếp",
    TaskState.QUEUED.value: "Đang chờ",
    TaskState.VALIDATING.value: "Đang kiểm tra",
    TaskState.PREPARING.value: "Đang chuẩn bị",
    TaskState.SUBMITTING.value: "Đang gửi engine",
    TaskState.GENERATING.value: "Đang tạo",
    TaskState.DOWNLOADING.value: "Đang tải",
    TaskState.VERIFYING.value: "Đang xác minh",
    TaskState.POSTPROCESSING.value: "Đang hoàn thiện",
    TaskState.SUCCEEDED.value: "Hoàn thành",
    TaskState.FAILED.value: "Thất bại",
    TaskState.CANCELLED.value: "Đã hủy",
    TaskState.CANCEL_REQUESTED.value: "Đang hủy",
    TaskState.RETRY_WAIT.value: "Chờ thử lại",
    TaskState.WAITING_DEPENDENCY.value: "Chờ bước trước",
    TaskState.WAITING_EXTERNAL.value: "Chờ thao tác ngoài",
    TaskState.WAITING_APPROVAL.value: "Chờ duyệt",
    TaskState.BLOCKED_DEPENDENCY.value: "Bị chặn bởi bước trước",
    TaskState.RECONCILE_REQUIRED.value: "Cần đối soát",
}


class QueuePage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._tasks = []
        layout = QVBoxLayout(self)
        title = QLabel("Hàng đợi")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(GuidancePanel(
            "Hướng dẫn Hàng đợi",
            "Mọi tác vụ tạo ảnh/video/giọng xuất hiện ở đây. Theo dõi trạng thái thật. "
            "Có thể hủy, chạy lại tác vụ lỗi, hoặc phục hồi sau crash. "
            "WAITING_EXTERNAL nghĩa là đang chờ bạn thao tác ngoài (ví dụ Google Flow).",
            action_text="Mở Tạo nhanh",
            action=lambda: self.window().goto_page("create") if hasattr(self.window(), "goto_page") else None,
        ))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Công đoạn", "Trạng thái", "Nội dung", "Tiến độ", "Lỗi", "Cập nhật"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.cancel_btn = self._action_button("Hủy tác vụ", self._cancel)
        self.retry_btn = self._action_button("Chạy lại tác vụ lỗi", self._retry)
        self.recover_btn = self._action_button("Phục hồi sau sự cố", self._recover)
        self.output_btn = self._action_button("Mở thư mục kết quả", self._open_output)
        for btn in (self.cancel_btn, self.retry_btn, self.recover_btn, self.output_btn):
            row.addWidget(btn)
        row.addStretch(1)
        layout.addLayout(row)
        flow = QHBoxLayout()
        for label, slot in (
            ("Mở gói Flow", self._open_package),
            ("Mở Google Flow", lambda: open_url(FLOW_URL)),
            ("Import kết quả Flow", self._import_flow),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(slot)
            flow.addWidget(btn)
        flow.addStretch(1)
        layout.addLayout(flow)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.timer = QTimer(self)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.reload)
        self._selection_changed()

    @staticmethod
    def _action_button(label: str, slot: Callable[[], None]) -> QPushButton:
        button = QPushButton(label)
        button.setObjectName("secondary")
        button.clicked.connect(slot)
        return button

    def on_shown(self) -> None:
        if not self.timer.isActive():
            self.timer.start()
        self.reload()

    def on_hidden(self) -> None:
        self.timer.stop()

    def reload(self) -> None:
        if self.ctx.services is None:
            return
        try:
            self._tasks = self.ctx.services.queue.list_tasks(limit=300)
        except StudioError as exc:
            show_error(self, exc)
            return
        selected_id = self._selected_task_id()
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(self._tasks))
            for row, task in enumerate(self._tasks):
                scene = task.request_json.get("scene")
                scene = scene if isinstance(scene, dict) else {}
                prompt = str(scene.get("prompt") or "")
                content = prompt.replace("\n", " ").strip()
                if len(content) > 90:
                    content = content[:87].rstrip() + "…"
                if not content:
                    content = (task.scene_id or task.id)[:8]
                values = [
                    KIND_LABELS.get(task.kind, task.kind),
                    STATE_LABELS.get(task.state, task.state),
                    content,
                    f"{(task.progress or 0) * 100:.0f}%" if task.progress is not None else "–",
                    task.error_code or "",
                    task.updated_at.strftime("%H:%M:%S"),
                ]
                for col, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    if col == 0:
                        item.setData(Qt.ItemDataRole.UserRole, task.id)
                    if col == 2 and prompt:
                        item.setToolTip(prompt)
                    if col == 4 and task.error_message:
                        item.setToolTip(task.error_message)
                    self.table.setItem(row, col, item)
        finally:
            self.table.setUpdatesEnabled(True)
        if selected_id:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item and item.data(Qt.ItemDataRole.UserRole) == selected_id:
                    self.table.selectRow(row)
                    break
        if self._tasks:
            active = sum(task.state in ACTIVE_TASK_STATES for task in self._tasks)
            waiting = sum(
                task.state
                in {
                    TaskState.PENDING.value,
                    TaskState.QUEUED.value,
                    TaskState.WAITING_DEPENDENCY.value,
                    TaskState.WAITING_EXTERNAL.value,
                    TaskState.WAITING_APPROVAL.value,
                    TaskState.RETRY_WAIT.value,
                }
                for task in self._tasks
            )
            self.status.setText(
                f"{len(self._tasks)} tác vụ gần nhất · {active} đang xử lý · {waiting} đang chờ."
            )
        else:
            self.status.setText("Chưa có tác vụ. Hãy tạo video hoặc import một dự án.")
        self._selection_changed()

    def _selected(self):
        row = self.table.currentRow()
        if 0 <= row < len(self._tasks):
            return self._tasks[row]
        return None

    def _selected_task_id(self) -> str | None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        task_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        return str(task_id) if task_id else None

    def _selection_changed(self) -> None:
        task = self._selected()
        if task is None:
            self.cancel_btn.setEnabled(False)
            self.retry_btn.setEnabled(False)
            self.output_btn.setEnabled(False)
            return
        self.cancel_btn.setEnabled(
            task.state not in {TaskState.SUCCEEDED.value, TaskState.FAILED.value, TaskState.CANCELLED.value}
        )
        self.retry_btn.setEnabled(
            task.state
            in {
                TaskState.FAILED.value,
                TaskState.BLOCKED_DEPENDENCY.value,
                TaskState.RETRY_WAIT.value,
            }
        )
        self.output_btn.setEnabled(task.state == TaskState.SUCCEEDED.value)

    def _cancel(self) -> None:
        task = self._selected()
        if not task:
            return
        try:
            self.ctx.services.queue.cancel(task.id)  # type: ignore[union-attr]
            self.reload()
        except StudioError as exc:
            show_error(self, exc)

    def _retry(self) -> None:
        task = self._selected()
        if not task:
            return
        try:
            self.ctx.services.queue.retry(task.id)  # type: ignore[union-attr]
            self.reload()
        except StudioError as exc:
            show_error(self, exc)

    def _recover(self) -> None:
        try:
            report = self.ctx.services.queue.recover_on_startup()  # type: ignore[union-attr]
            self.status.setText(f"Phục hồi: {report}")
            self.reload()
        except StudioError as exc:
            show_error(self, exc)

    def _open_output(self) -> None:
        task = self._selected()
        if not task:
            return
        asset_id = None
        with self.ctx.db.session() as session:
            from ...infrastructure.db.models import TaskOutput

            out = session.query(TaskOutput).filter_by(task_id=task.id).first()
            asset_id = out.asset_id if out else None
        if not asset_id:
            QMessageBox.information(self, "Chưa có output", "Task này chưa tạo ra tệp.")
            return
        asset = self.ctx.services.assets.get(asset_id)  # type: ignore[union-attr]
        open_path(asset.absolute_path.parent)

    def _open_package(self) -> None:
        task = self._selected()
        if not task:
            return
        try:
            data = self.ctx.services.handoff.get(task.id)  # type: ignore[union-attr]
        except StudioError as exc:
            show_error(self, exc)
            return
        package = self.ctx.layout.root / data["package_path"]
        prompt = package / "prompt.txt"
        if prompt.is_file():
            QApplication.clipboard().setText(prompt.read_text(encoding="utf-8"))
        open_path(package)
        self.status.setText("Đã mở gói Flow và copy prompt. Không tự upload hay đọc cookie.")

    def _import_flow(self) -> None:
        task = self._selected()
        if not task:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn clip đã tải từ Flow", "", "Video (*.mp4 *.webm *.mov *.mkv)"
        )
        if not path:
            return
        try:
            asset = self.ctx.services.handoff.import_result(task.id, Path(path))  # type: ignore[union-attr]
            self.ctx.services.handoff.complete_import(  # type: ignore[union-attr]
                task.id, asset.id, self.ctx.services.queue  # type: ignore[union-attr]
            )
            self.status.setText(
                f"Đã import {asset.relative_path} (provenance external_manual, "
                "provider claim do người dùng khai báo)."
            )
            self.reload()
        except StudioError as exc:
            show_error(self, exc)
