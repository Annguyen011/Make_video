"""Workspace dashboard and quick navigation."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...application.environment import EnvironmentReport, check_environment
from ...domain.errors import StudioError
from ...domain.models import ACTIVE_TASK_STATES, TaskState
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async
from .common import show_error


class OverviewPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.report: EnvironmentReport | None = None
        self._worker = None

        layout = QVBoxLayout(self)
        title = QLabel("Tổng quan")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        intro = QLabel(
            "Tạo video, theo dõi tiến độ và mở kết quả trong cùng một không gian làm việc."
        )
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        actions = QHBoxLayout()
        self.create_btn = QPushButton("＋  Tạo video mới")
        self.create_btn.clicked.connect(lambda: self._go("create"))
        actions.addWidget(self.create_btn)
        self.library_btn = QPushButton("Mở thư viện")
        self.library_btn.setObjectName("secondary")
        self.library_btn.clicked.connect(lambda: self._go("library"))
        actions.addWidget(self.library_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        metrics = QHBoxLayout()
        self.active_value = self._metric(metrics, "Đang xử lý")
        self.waiting_value = self._metric(metrics, "Trong hàng đợi")
        self.video_value = self._metric(metrics, "Video trong thư viện")
        layout.addLayout(metrics)

        self.status_box = QGroupBox("Tình trạng hệ thống")
        self.status_layout = QVBoxLayout(self.status_box)
        self.status_label = QLabel("Đang kiểm tra…")
        self.status_label.setWordWrap(True)
        self.status_layout.addWidget(self.status_label)
        layout.addWidget(self.status_box)

        buttons = QHBoxLayout()
        self.recheck = QPushButton("Kiểm tra lại")
        self.recheck.setObjectName("secondary")
        self.recheck.clicked.connect(self.refresh)
        buttons.addWidget(self.recheck)
        self.open_models = QPushButton("Thiết lập AI Models")
        self.open_models.setObjectName("secondary")
        self.open_models.clicked.connect(lambda: self._go("providers"))
        buttons.addWidget(self.open_models)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addStretch(1)

    @staticmethod
    def _metric(layout: QHBoxLayout, title: str) -> QLabel:
        card = QFrame()
        card.setObjectName("metricCard")
        card_layout = QVBoxLayout(card)
        value = QLabel("–")
        value.setObjectName("metricValue")
        label = QLabel(title)
        label.setObjectName("muted")
        card_layout.addWidget(value)
        card_layout.addWidget(label)
        layout.addWidget(card, 1)
        return value

    def _go(self, key: str) -> None:
        window = self.window()
        if hasattr(window, "goto_page"):
            window.goto_page(key)  # type: ignore[attr-defined]

    def on_shown(self) -> None:
        self._refresh_activity()
        if self.report is None:
            self.refresh()

    def _refresh_activity(self) -> None:
        services = self.ctx.services
        if services is None:
            return
        try:
            tasks = services.queue.list_tasks(limit=300)
            videos = services.assets.list_assets(kind="video", limit=300)
        except StudioError as exc:
            show_error(self, exc)
            return
        self.active_value.setText(str(sum(task.state in ACTIVE_TASK_STATES for task in tasks)))
        waiting_states = {
            TaskState.PENDING.value,
            TaskState.QUEUED.value,
            TaskState.WAITING_DEPENDENCY.value,
            TaskState.WAITING_EXTERNAL.value,
            TaskState.WAITING_APPROVAL.value,
            TaskState.RETRY_WAIT.value,
        }
        self.waiting_value.setText(str(sum(task.state in waiting_states for task in tasks)))
        self.video_value.setText(str(len(videos)))

    def refresh(self) -> None:
        self.recheck.setEnabled(False)
        self.status_label.setText("Đang kiểm tra…")

        def done(report: EnvironmentReport) -> None:
            self.report = report
            self.recheck.setEnabled(True)
            self.ctx.env = report
            lines = [
                f"FFmpeg: {'OK - ' + (report.ffmpeg.version or '') if report.ffmpeg.found else 'THIẾU'}",
                f"ffprobe: {'OK' if report.ffprobe.found else 'THIẾU'}",
                f"ComfyUI: "
                + (
                    "ĐÃ KẾT NỐI — cần workflow được xác minh"
                    if report.engine.reachable
                    else f"CHƯA KẾT NỐI — {report.engine.detail}"
                ),
                f"GPU: {report.hardware.gpu_name or 'Không phát hiện'}",
                f"RAM: {report.hardware.ram_total_mib or '?'} MiB (khả dụng {report.hardware.ram_available_mib or '?'})",
                f"Dung lượng trống: {report.hardware.disk_free_gib or '?'} GiB",
            ]
            lines.extend("• " + warning for warning in report.warnings)
            self.status_label.setText("\n".join(lines))

        self._worker = run_async(
            check_environment,
            self.ctx.config,
            on_result=safe_callback(self, done),
            on_error=safe_callback(
                self,
                lambda msg: (
                    self.recheck.setEnabled(True),
                    self.status_label.setText(f"Lỗi kiểm tra môi trường: {msg}"),
                ),
            ),
        )
