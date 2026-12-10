"""AI Models page: ComfyUI connection and provider profiles."""

from __future__ import annotations

import shlex
import socket
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...application.comfy_manager import (
    ComfyProcessManager,
    parse_comfy_command,
    resolve_python_for_comfy,
)
from ...application.environment import EngineStatus, check_engine
from ...infrastructure.db.repositories import get_setting, set_setting
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async


class ProvidersPage(QWidget):
    connection_status_changed = Signal(bool, str)

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._connection_check_pending = False
        self._engine_reachable: bool | None = None
        self._profile_count = 0
        self._cpu_retry_pending = False
        self._comfy_manager = ComfyProcessManager(self)
        self._comfy_manager.log_line.connect(self._append_comfy_log)
        self._comfy_manager.state_changed.connect(self._on_comfy_state)
        self._comfy_manager.ready_changed.connect(self._on_comfy_ready)
        self._comfy_manager.process.finished.connect(self._retry_cpu_mode)
        self._comfy_process = self._comfy_manager.process  # compat for main window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        title = QLabel("AI Models")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        subtitle = QLabel(
            "Kết nối ComfyUI để tạo video AI thật. Nếu chưa có ComfyUI, bạn vẫn tạo được video MP4 "
            "bằng Ảnh → Video (local FFmpeg) hoặc Ghép video."
        )
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        from ..components import GuidancePanel
        layout.addWidget(GuidancePanel(
            "Hướng dẫn AI Engine (ComfyUI)",
            "Bước 1: Chạy ComfyUI trên máy bạn. Bước 2: Dán URL (thường http://127.0.0.1:8188) và bấm Kiểm tra kết nối. "
            "Bước 3: Nạp workflow/model đã xác minh. Chỉ khi có workflow/model hợp lệ mới tạo AI thật. "
            "Nếu thiếu CUDA, có thể thử CPU (chậm).",
            action_text="Mở Hướng dẫn",
            action=lambda: self.window().goto_page("guide") if hasattr(self.window(), "goto_page") else None,
        ))

        guide_card = QFrame()
        guide_card.setObjectName("guideCard")
        guide_layout = QVBoxLayout(guide_card)
        guide_layout.setContentsMargins(14, 12, 14, 12)
        guide_layout.setSpacing(5)
        guide_title = QLabel("Bắt đầu từ đây")
        guide_title.setObjectName("guideTitle")
        self.next_step_label = QLabel(
            "Ứng dụng đang kiểm tra ComfyUI. Kết nối thành công chưa có nghĩa là đã có model "
            "và workflow để tạo video AI."
        )
        self.next_step_label.setObjectName("guideText")
        self.next_step_label.setWordWrap(True)
        guide_layout.addWidget(guide_title)
        guide_layout.addWidget(self.next_step_label)
        layout.addWidget(guide_card)

        box = QGroupBox("1 · Kết nối ComfyUI")
        box_layout = QVBoxLayout(box)
        box_layout.setSpacing(10)

        self.status_card = QFrame()
        self.status_card.setObjectName("statusCard")
        status_layout = QVBoxLayout(self.status_card)
        status_layout.setContentsMargins(12, 10, 12, 10)
        self.status_badge = QLabel("● Chưa kiểm tra")
        self.status_badge.setObjectName("statusBadge")
        self.status_badge.setProperty("state", "neutral")
        self.status_detail = QLabel("Nhập URL ComfyUI rồi bấm Kiểm tra kết nối.")
        self.status_detail.setWordWrap(True)
        self.status_detail.setObjectName("muted")
        status_layout.addWidget(self.status_badge)
        status_layout.addWidget(self.status_detail)
        box_layout.addWidget(self.status_card)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("http://127.0.0.1:8188")
        self.test_btn = QPushButton("Kiểm tra kết nối")
        self.test_btn.clicked.connect(self.test_connection)
        self.save_btn = QPushButton("Lưu URL")
        self.save_btn.setObjectName("secondary")
        self.save_btn.clicked.connect(self.save_url)
        self.open_btn = QPushButton("Mở link")
        self.open_btn.setObjectName("secondary")
        self.open_btn.clicked.connect(self.open_link)
        self.auto_btn = QPushButton("Tự tìm link")
        self.auto_btn.setObjectName("secondary")
        self.auto_btn.clicked.connect(self.auto_find_link)
        self.copy_btn = QPushButton("Copy link")
        self.copy_btn.setObjectName("secondary")
        self.copy_btn.clicked.connect(self.copy_link)
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(self.test_btn)
        box_layout.addLayout(url_row)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)
        actions_row.addWidget(self.open_btn)
        actions_row.addWidget(self.auto_btn)
        actions_row.addWidget(self.copy_btn)
        actions_row.addWidget(self.save_btn)
        actions_row.addStretch(1)
        box_layout.addLayout(actions_row)

        quick = QHBoxLayout()
        quick.setSpacing(8)
        quick_label = QLabel("Link nhanh:")
        quick_label.setObjectName("muted")
        quick.addWidget(quick_label)
        for port in (8188, 8189, 8190):
            btn = QPushButton(f"127.0.0.1:{port}")
            btn.setObjectName("secondary")
            btn.clicked.connect(lambda _=False, p=port: self._use_quick_port(p))
            quick.addWidget(btn)
        self.copy_cmd_btn = QPushButton("Copy lệnh chạy ComfyUI")
        self.copy_cmd_btn.setObjectName("secondary")
        self.copy_cmd_btn.clicked.connect(self.copy_run_command)
        quick.addWidget(self.copy_cmd_btn)
        quick.addStretch(1)
        box_layout.addLayout(quick)

        self.conn_label = QLabel("Chưa kiểm tra.")
        self.conn_label.setWordWrap(True)
        self.conn_label.setObjectName("muted")
        box_layout.addWidget(self.conn_label)

        note = QLabel(
            "Mẹo: nếu chưa chạy ComfyUI, app không thể 'vào' được địa chỉ local. "
            "Hãy chạy ComfyUI trước, sau đó bấm Tự tìm link / Kiểm tra kết nối. "
            "App không tự tải model, không cài driver, không mở cổng Internet."
        )
        note.setObjectName("hint")
        note.setWordWrap(True)
        box_layout.addWidget(note)
        layout.addWidget(box)

        run_box = QGroupBox("2 · Chạy ComfyUI trong app (tùy chọn)")
        run_layout = QVBoxLayout(run_box)
        run_layout.setSpacing(8)
        run_form = QHBoxLayout()
        self.comfy_dir_edit = QLineEdit()
        self.comfy_dir_edit.setPlaceholderText("Thư mục cài ComfyUI (chứa main.py)")
        browse_dir = QPushButton("Chọn thư mục")
        browse_dir.setObjectName("secondary")
        browse_dir.clicked.connect(self._pick_comfy_dir)
        run_form.addWidget(self.comfy_dir_edit, 1)
        run_form.addWidget(browse_dir)
        run_layout.addLayout(run_form)

        cmd_row = QHBoxLayout()
        self.comfy_cmd_edit = QLineEdit()
        self.comfy_cmd_edit.setPlaceholderText(
            "python main.py --listen 127.0.0.1 --port 8188 [--cpu]"
        )
        self.run_comfy_btn = QPushButton("Chạy ComfyUI (trong app)")
        self.run_comfy_btn.clicked.connect(self.start_comfy)
        self.stop_comfy_btn = QPushButton("Dừng")
        self.stop_comfy_btn.setObjectName("secondary")
        self.stop_comfy_btn.clicked.connect(self.stop_comfy)
        self.stop_comfy_btn.setEnabled(False)
        save_run = QPushButton("Lưu")
        save_run.setObjectName("secondary")
        save_run.clicked.connect(self._save_comfy_settings)
        cmd_row.addWidget(self.comfy_cmd_edit, 1)
        cmd_row.addWidget(self.run_comfy_btn)
        cmd_row.addWidget(self.stop_comfy_btn)
        cmd_row.addWidget(save_run)
        run_layout.addLayout(cmd_row)

        self.comfy_log = QPlainTextEdit()
        self.comfy_log.setReadOnly(True)
        self.comfy_log.setMaximumBlockCount(400)
        self.comfy_log.setPlaceholderText("Log ComfyUI sẽ hiện ở đây...")
        self.comfy_log.setMinimumHeight(110)
        run_layout.addWidget(self.comfy_log)
        run_hint = QLabel(
            "Chọn thư mục có main.py rồi bấm Chạy. Ứng dụng không tự tải model. "
            "Có thể thêm cờ ComfyUI như --cpu vào lệnh nếu PyTorch không có CUDA. "
            "Bạn cũng có thể chạy ComfyUI bên ngoài và dùng Kiểm tra kết nối."
        )
        run_hint.setObjectName("muted")
        run_hint.setWordWrap(True)
        run_layout.addWidget(run_hint)
        layout.addWidget(run_box)

        box2 = QGroupBox("3 · Workflow profile đã nạp")
        box2_layout = QVBoxLayout(box2)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Provider profile", "Modes", "Pricing", "Health", "License"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        for column, width in enumerate((180, 130, 120, 110)):
            self.table.setColumnWidth(column, width)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        box2_layout.addWidget(self.table)
        profiles_hint = QLabel(
            "ComfyUI chỉ là engine. Để tạo video AI cần workflow profile đã xác minh và model tương thích. "
            "Nếu chưa có profile, hãy dùng Ảnh → Video để xuất video local."
        )
        profiles_hint.setObjectName("muted")
        profiles_hint.setWordWrap(True)
        box2_layout.addWidget(profiles_hint)
        layout.addWidget(box2, 1)
        self._load()
        self._connection_timer = QTimer(self)
        self._connection_timer.setInterval(5000)
        self._connection_timer.timeout.connect(self._refresh_connection_status)
        self._connection_timer.start()
        QTimer.singleShot(0, self._refresh_connection_status)

    def _load(self) -> None:
        try:
            with self.ctx.db.session() as session:
                url = get_setting(session, "comfyui_url", self.ctx.config.comfyui_url)
                comfy_dir = get_setting(session, "comfyui_dir", "")
                comfy_cmd = get_setting(session, "comfyui_command", "")
        except Exception:  # noqa: BLE001
            url = self.ctx.config.comfyui_url
            comfy_dir = ""
            comfy_cmd = ""
        self.url_edit.setText(str(url))
        self.comfy_dir_edit.setText(str(comfy_dir or ""))
        if comfy_cmd:
            self.comfy_cmd_edit.setText(str(comfy_cmd))
        else:
            self._sync_default_comfy_cmd()
        caps_list = []
        if self.ctx.services is not None:
            try:
                caps_list = self.ctx.services.providers.all_capabilities()
            except Exception:  # noqa: BLE001 - a broken adapter must not break the page
                caps_list = []
                self._set_status("bad", "Không đọc được danh sách model. Xem log chi tiết.")
        self.table.setRowCount(len(caps_list))
        self._profile_count = len(caps_list)
        for row, caps in enumerate(caps_list):
            values = [
                caps.provider_id,
                ", ".join(m.value for m in caps.modes) or "–",
                caps.pricing.value,
                caps.health.value,
                caps.license_reference or "chưa xác minh",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                self.table.setItem(row, col, item)
        if not caps_list:
            self.conn_label.setText(
                "Chưa có profile nào được nạp. Thư mục workflows/ hiện chưa có profile đã xác minh."
            )
        self._update_next_step()

    def _normalize_url(self) -> str:
        url = self.url_edit.text().strip().rstrip("/")
        if not url:
            url = self.ctx.config.comfyui_url
        # Accept users pasting full endpoint like /system_stats
        for suffix in ("/system_stats", "/prompt", "/queue"):
            if url.endswith(suffix):
                url = url[: -len(suffix)]
                break
        self.url_edit.setText(url)
        return url

    def _set_status(self, state: str, text: str) -> None:
        labels = {
            "ok": "ComfyUI ĐANG CHẠY",
            "bad": "Chưa kết nối",
            "warn": "Cần kiểm tra",
            "neutral": "Chưa kiểm tra",
        }
        state = state if state in labels else "neutral"
        label = labels[state]
        self.status_badge.setText(f"● {label}")
        self.status_badge.setProperty("state", state)
        self.status_badge.style().unpolish(self.status_badge)
        self.status_badge.style().polish(self.status_badge)
        self.status_detail.setText(text)

    def _sync_default_comfy_cmd(self) -> None:
        url = self._normalize_url()
        try:
            from urllib.parse import urlparse

            port = urlparse(url).port or 8188
        except Exception:
            port = 8188
        self.comfy_cmd_edit.setText(f"python3 main.py --listen 127.0.0.1 --port {port}")

    def _pick_comfy_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Chọn thư mục ComfyUI")
        if path:
            self.comfy_dir_edit.setText(path)

    def _save_comfy_settings(self) -> None:
        with self.ctx.db.session() as session:
            set_setting(session, "comfyui_dir", self.comfy_dir_edit.text().strip())
            set_setting(session, "comfyui_command", self.comfy_cmd_edit.text().strip())
        self.conn_label.setText("Đã lưu cài đặt chạy ComfyUI.")

    def _append_comfy_log(self, text: str) -> None:
        text = text.rstrip()
        if text:
            self.comfy_log.appendPlainText(text)
        if (
            "Torch not compiled with CUDA enabled" not in text
            or self._engine_reachable is True
        ):
            return
        try:
            args = parse_comfy_command(self.comfy_cmd_edit.text())
        except ValueError as exc:
            self._set_status("bad", f"PyTorch không có CUDA; lệnh ComfyUI cũng chưa hợp lệ: {exc}")
            return
        if "--cpu" in args:
            self._set_status(
                "bad",
                "ComfyUI vẫn không khởi động dù đã bật --cpu. Xem log để biết lỗi tiếp theo.",
            )
            return
        command = self.comfy_cmd_edit.text().strip()
        self.comfy_cmd_edit.setText(f"{command} --cpu".strip())
        self._cpu_retry_pending = True
        self.next_step_label.setText(
            "PyTorch của ComfyUI không có CUDA. Ứng dụng sẽ thử khởi động lại bằng --cpu; "
            "xử lý model trên CPU có thể rất chậm."
        )
        self._set_status(
            "warn",
            "Đã phát hiện PyTorch CPU-only; đang chuẩn bị thử lại ComfyUI với cờ --cpu.",
        )

    def _retry_cpu_mode(self, exit_code: int, _exit_status) -> None:
        if not self._cpu_retry_pending:
            return
        self._cpu_retry_pending = False
        if exit_code != 1 or self._comfy_manager.shutting_down:
            return
        self.comfy_log.appendPlainText(
            "[app] Thử khởi động lại ComfyUI một lần ở chế độ CPU (--cpu)."
        )
        QTimer.singleShot(0, self.start_comfy)

    def start_comfy(self) -> None:
        comfy_dir_text = self.comfy_dir_edit.text().strip()
        if not comfy_dir_text:
            self._set_status("bad", "Chưa chọn thư mục ComfyUI.")
            return
        comfy_dir = Path(comfy_dir_text).expanduser()
        main_py = comfy_dir / "main.py"
        if not main_py.is_file():
            self._set_status("bad", f"Không thấy main.py trong {comfy_dir}.")
            return

        from urllib.parse import urlparse

        url = self._normalize_url()
        parsed = urlparse(url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 8188
        if self._port_in_use(host, port):
            self._set_status(
                "bad",
                f"Cổng {port} đang được dùng. Nếu ComfyUI đã chạy, bấm 'Kiểm tra kết nối'. Nếu là app khác, đổi URL sang cổng trống rồi thử lại.",
            )
            return

        python_exe = resolve_python_for_comfy(comfy_dir)
        try:
            extra_args = parse_comfy_command(self.comfy_cmd_edit.text())
            self._engine_reachable = None
            self._comfy_manager.start(
                comfy_dir=comfy_dir,
                host=host,
                port=port,
                python_exe=python_exe,
                extra_args=extra_args,
                target_url=url,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            self._set_status("bad", f"Không chạy được ComfyUI: {exc}")
            return
        self.run_comfy_btn.setEnabled(False)
        self.stop_comfy_btn.setEnabled(True)
        self._set_status("warn", "Đã khởi động ComfyUI. Đang đợi /system_stats phản hồi thật...")

    def stop_comfy(self) -> None:
        if not self._comfy_manager.is_running():
            self._set_status("warn", "ComfyUI do app quản lý hiện không chạy. (App không dừng process không do app khởi chạy.)")
            return
        self._comfy_manager.stop()
        self._set_status("warn", "Đã gửi yêu cầu dừng ComfyUI do app quản lý.")

    def _on_comfy_state(self, _state: object) -> None:
        running = self._comfy_manager.is_running()
        self.run_comfy_btn.setEnabled(not running)
        self.stop_comfy_btn.setEnabled(running)

    def _on_comfy_ready(self, status: EngineStatus) -> None:
        if not status.reachable:
            self._apply_connection_status(status)
            return

        try:
            reload_engine = getattr(self.ctx.services, "reload_engine", None)
            if reload_engine is None:
                raise RuntimeError("Không có dịch vụ nạp lại workflow profile.")
            reload_engine(status.url)
            self._load()
        except Exception as exc:  # noqa: BLE001 - prevent exceptions escaping a Qt signal
            from ...domain.errors import StudioError

            detail = exc.message_vi if isinstance(exc, StudioError) else str(exc)
            message = f"ComfyUI đã kết nối nhưng không nạp lại được workflow profile: {detail}"
            self._apply_connection_status(status)
            self._set_status("warn", message)
            self.conn_label.setText(message)
            self.next_step_label.setText(message)
            self._append_comfy_log(f"[app] {message}")
            # Show friendly notification instead of raw English error
            mw = self.window()
            if hasattr(mw, "notify"):
                mw.notify(f"Lỗi nạp model: {detail}", "error", 6000)
            return

        self._apply_connection_status(status)

    def _apply_connection_status(self, status: EngineStatus) -> None:
        self._engine_reachable = status.reachable
        if status.reachable:
            devices = status.system_stats.get("devices") or []
            device = devices[0].get("name") if devices else None
            message = f"ComfyUI đang chạy tại {status.url}."
            if device:
                message += f" Thiết bị: {device}."
            self._set_status("ok", message)
            self.conn_label.setText(message)
        else:
            message = f"Không kết nối được tới {status.url}: {status.detail}"
            self._set_status("bad", message)
            self.conn_label.setText(message)
        self.connection_status_changed.emit(status.reachable, message)
        self._update_next_step()

    def _update_next_step(self) -> None:
        if self._engine_reachable is None:
            text = (
                "Ứng dụng đang kiểm tra ComfyUI. Kết nối thành công chưa có nghĩa là đã có model "
                "và workflow để tạo video AI."
            )
        elif not self._engine_reachable:
            text = (
                "ComfyUI chưa kết nối. Chọn thư mục ComfyUI ở bước 2 rồi bấm Chạy, "
                "hoặc khởi chạy ComfyUI bên ngoài rồi bấm Kiểm tra kết nối. "
                "Bạn vẫn có thể tạo video local ở mục Ảnh → Video."
            )
        elif self._profile_count == 0:
            text = (
                "ComfyUI đã kết nối. Bước tiếp theo là nạp workflow profile đã xác minh cùng model tương thích. "
                "Hiện chưa có profile nên chưa thể tạo video AI; có thể dùng Ảnh → Video để làm video local."
            )
        else:
            text = (
                "ComfyUI đã kết nối và có workflow profile. Mở Tạo nhanh để xem các chế độ khả dụng; "
                "nếu profile chưa hỗ trợ video, dùng Ảnh → Video để xuất bản local."
            )
        self.next_step_label.setText(text)

    def _refresh_connection_status(self) -> None:
        if self._connection_check_pending:
            return
        url = self.url_edit.text().strip() or self.ctx.config.comfyui_url
        self._connection_check_pending = True
        self.test_btn.setEnabled(False)

        def done(status: EngineStatus) -> None:
            self._connection_check_pending = False
            self.test_btn.setEnabled(True)
            self._apply_connection_status(status)

        def failed(message: str) -> None:
            self._connection_check_pending = False
            self.test_btn.setEnabled(True)
            detail = f"Lỗi kiểm tra kết nối ComfyUI: {message}"
            self._set_status("bad", detail)
            self.conn_label.setText(detail)
            self.connection_status_changed.emit(False, detail)
            mw = self.window()
            if hasattr(mw, "notify"):
                mw.notify(detail, "error", 6000)

        self._connection_worker = run_async(
            check_engine,
            url,
            on_result=safe_callback(self, done),
            on_error=safe_callback(self, failed),
        )

    def _on_comfy_finished(self, code: int, _status: object) -> None:
        self.run_comfy_btn.setEnabled(True)
        self.stop_comfy_btn.setEnabled(False)
        if code == 0:
            self._set_status("warn", "ComfyUI đã dừng.")
        else:
            self._set_status("bad", f"ComfyUI thoát với mã lỗi {code}. Xem log bên dưới.")

    def _on_comfy_error(self, _error: object) -> None:
        msg = self._comfy_manager.process.errorString() if self._comfy_manager else "unknown error"
        self._append_comfy_log(f"[app] Lỗi process: {msg}")

    def _use_quick_port(self, port: int) -> None:
        url = f"http://127.0.0.1:{port}"
        self.url_edit.setText(url)
        self._set_status("warn", f"Đã chọn {url}. Bấm Kiểm tra kết nối hoặc Mở link.")
        self.conn_label.setText(f"Đã chọn {url}.")

    def copy_link(self) -> None:
        url = self._normalize_url()
        QApplication.clipboard().setText(url)
        self.conn_label.setText(f"Đã copy link: {url}")
        self._set_status("warn", f"Đã copy {url}. Dán vào trình duyệt nếu cần.")

    def copy_run_command(self) -> None:
        url = self._normalize_url()
        from urllib.parse import urlparse

        parsed = urlparse(url)
        port = parsed.port or 8188
        try:
            extra_args = parse_comfy_command(self.comfy_cmd_edit.text())
        except ValueError as exc:
            self._set_status("bad", f"Lệnh ComfyUI không hợp lệ: {exc}")
            return
        cmd = shlex.join(
            ["python", "main.py", "--listen", "127.0.0.1", "--port", str(port), *extra_args]
        )
        QApplication.clipboard().setText(cmd)
        self.conn_label.setText(
            f"Đã copy lệnh chạy ComfyUI (port {port}). Hãy chạy lệnh này trong thư mục ComfyUI, rồi bấm Kiểm tra kết nối."
        )
        self._set_status("warn", f"Đã copy lệnh chạy ComfyUI cho {url}.")

    def open_link(self) -> None:
        url = self._normalize_url()
        QDesktopServices.openUrl(QUrl(url))
        self.conn_label.setText(f"Đã mở {url} trong trình duyệt. Nếu chưa chạy ComfyUI thì trang sẽ không mở được.")
        self._set_status("warn", f"Đã mở {url}. Nếu ComfyUI chưa chạy, trình duyệt sẽ báo không vào được — đó là dấu hiệu cần khởi động ComfyUI.")

    def _is_reachable(self, url: str) -> bool:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or 8188
            with socket.create_connection((host, port), timeout=0.35):
                return True
        except OSError:
            return False

    def _port_in_use(self, host: str, port: int) -> bool:
        try:
            with socket.create_connection((host, port), timeout=0.25):
                return True
        except OSError:
            return False

    def _suggest_free_local_port(self, start: int = 8188) -> int:
        # Pick a free local port for launching ComfyUI (does not start anything).
        for port in range(start, start + 20):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    s.bind(("127.0.0.1", port))
                except OSError:
                    continue
                return port
        return start

    def auto_find_link(self) -> None:
        current = self._normalize_url()
        self.auto_btn.setEnabled(False)
        self.conn_label.setText("Đang tìm link ComfyUI đang chạy...")

        def work() -> dict:
            candidates: list[str] = [current, self.ctx.config.comfyui_url.rstrip("/")]
            for host in ("127.0.0.1", "localhost"):
                for port in (8188, 8189, 8190, 8000, 3000):
                    candidates.append(f"http://{host}:{port}")
            seen: set[str] = set()
            ordered: list[str] = []
            for url in candidates:
                url = url.rstrip("/")
                if url and url not in seen:
                    seen.add(url)
                    ordered.append(url)
            # Prefer a real ComfyUI (/system_stats responds).
            for url in ordered:
                try:
                    status = check_engine(url, timeout=0.8)
                except Exception:
                    status = None
                if status and status.reachable:
                    return {"found": url, "kind": "comfyui"}
            # Next: any port listening.
            for url in ordered:
                if self._is_reachable(url):
                    return {"found": url, "kind": "open_port"}
            free_port = self._suggest_free_local_port(8188)
            return {"found": f"http://127.0.0.1:{free_port}", "kind": "suggested", "port": free_port}

        def done(result: dict) -> None:
            self.auto_btn.setEnabled(True)
            url = str(result["found"])
            kind = result.get("kind")
            self.url_edit.setText(url)
            if kind == "comfyui":
                self.conn_label.setText(f"Tìm thấy ComfyUI đang chạy: {url}. Đã mở link.")
                self._set_status("ok", f"Tìm thấy ComfyUI đang chạy tại {url}. Bạn có thể bấm Lưu URL.")
                QDesktopServices.openUrl(QUrl(url))
            elif kind == "open_port":
                self.conn_label.setText(
                    f"Thấy cổng đang mở tại {url} (chưa xác nhận là ComfyUI). "
                    "Đã điền URL; bấm 'Kiểm tra kết nối' để xác nhận, hoặc bấm 'Mở link'."
                )
                self._set_status("warn", f"Cổng đang mở tại {url}, nhưng chưa xác nhận là ComfyUI.")
                QDesktopServices.openUrl(QUrl(url))
            else:
                port = result.get("port", 8188)
                self.conn_label.setText(
                    "Chưa thấy ComfyUI nào đang chạy. "
                    f"Gợi ý link/port trống: {url}. "
                    "Hãy chạy ComfyUI rồi bấm Kiểm tra kết nối. "
                    f"Ví dụ (trong thư mục ComfyUI): python main.py --listen 127.0.0.1 --port {port}. "
                    "Nếu chưa có ComfyUI, vẫn tạo video được bằng Ảnh → Video (local) hoặc Ghép video."
                )
                self._set_status(
                    "bad",
                    f"Chưa có ComfyUI đang chạy. Gợi ý port trống: {url}. "
                    "Chọn thư mục ComfyUI bên dưới rồi bấm 'Chạy ComfyUI (trong app)', hoặc chạy thủ công rồi bấm Kiểm tra kết nối.",
                )

        def failed(msg: str) -> None:
            self.auto_btn.setEnabled(True)
            self.conn_label.setText(f"Lỗi khi tìm link: {msg}")
            self._set_status("bad", f"Lỗi khi tìm link: {msg}")

        self._auto_worker = run_async(
            work,
            on_result=safe_callback(self, done),
            on_error=safe_callback(self, failed),
        )

    def save_url(self) -> None:
        url = self._normalize_url()
        try:
            with self.ctx.db.session() as session:
                set_setting(session, "comfyui_url", url)
            if self.ctx.services is not None and getattr(self.ctx.services, "reload_engine", None):
                self.ctx.services.reload_engine(url)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001 - show actionable error in UI
            from ...domain.errors import StudioError

            msg = exc.message_vi if isinstance(exc, StudioError) else str(exc)
            self.conn_label.setText(f"Không lưu được URL: {msg}")
            mw = self.window()
            if hasattr(mw, "notify"):
                mw.notify(f"Lỗi lưu URL model: {msg}", "error", 6000)
            return
        self._load()
        self.conn_label.setText(f"Đã lưu URL ({url}) và nạp lại workflow profiles.")
        self._set_status("warn", f"Đã lưu {url}. Bấm Kiểm tra kết nối để xác nhận ComfyUI đang chạy.")

    def test_connection(self) -> None:
        url = self._normalize_url()
        self.conn_label.setText(f"Đang kết nối {url} …")
        self._set_status("warn", f"Đang kiểm tra {url} ...")
        self._refresh_connection_status()

    def on_shown(self) -> None:
        self._load()
        running = self._comfy_manager.is_running()
        self.run_comfy_btn.setEnabled(not running)
        self.stop_comfy_btn.setEnabled(running)
        self._refresh_connection_status()
