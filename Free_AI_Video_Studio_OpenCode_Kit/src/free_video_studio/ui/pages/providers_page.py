"""AI Models page: ComfyUI connection and provider profiles."""

from __future__ import annotations

import shlex
import socket
from pathlib import Path

from PySide6.QtCore import QProcess, QUrl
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

from ...application.environment import EngineStatus, check_engine
from ...infrastructure.db.repositories import get_setting, set_setting
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async


class ProvidersPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._comfy_process: QProcess | None = None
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

        box = QGroupBox("Kết nối ComfyUI")
        box_layout = QVBoxLayout(box)
        box_layout.setSpacing(10)

        self.status_card = QFrame()
        self.status_card.setObjectName("statusCard")
        status_layout = QVBoxLayout(self.status_card)
        status_layout.setContentsMargins(12, 10, 12, 10)
        self.status_badge = QLabel("● Chưa kiểm tra")
        self.status_badge.setObjectName("statusNeutral")
        self.status_detail = QLabel("Nhập URL ComfyUI rồi bấm Kiểm tra kết nối.")
        self.status_detail.setWordWrap(True)
        self.status_detail.setObjectName("muted")
        status_layout.addWidget(self.status_badge)
        status_layout.addWidget(self.status_detail)
        box_layout.addWidget(self.status_card)

        row = QHBoxLayout()
        row.setSpacing(8)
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
        row.addWidget(self.url_edit, 1)
        row.addWidget(self.test_btn)
        row.addWidget(self.open_btn)
        row.addWidget(self.auto_btn)
        row.addWidget(self.copy_btn)
        row.addWidget(self.save_btn)
        box_layout.addLayout(row)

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

        run_box = QGroupBox("Chạy ComfyUI trong app (tùy chọn)")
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
        self.comfy_cmd_edit.setPlaceholderText("Lệnh chạy, vd: python main.py --listen 127.0.0.1 --port 8188")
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
            "Chỉ chạy khi bạn đã cài ComfyUI. App không tự tải/cài ComfyUI hay model. "
            "Sau khi chạy, bấm 'Kiểm tra kết nối'."
        )
        run_hint.setObjectName("muted")
        run_hint.setWordWrap(True)
        run_layout.addWidget(run_hint)
        layout.addWidget(run_box)

        box2 = QGroupBox("Engine/profile đã nạp")
        box2_layout = QVBoxLayout(box2)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Provider profile", "Modes", "Pricing", "Health", "License"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        box2_layout.addWidget(self.table)
        layout.addWidget(box2, 1)
        self._load()

    def _load(self) -> None:
        with self.ctx.db.session() as session:
            url = get_setting(session, "comfyui_url", self.ctx.config.comfyui_url)
            comfy_dir = get_setting(session, "comfyui_dir", "")
            comfy_cmd = get_setting(session, "comfyui_command", "")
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
        self.table.setRowCount(len(caps_list))
        for row, caps in enumerate(caps_list):
            values = [
                caps.provider_id,
                ", ".join(m.value for m in caps.modes) or "–",
                caps.pricing.value,
                caps.health.value,
                caps.license_reference or "chưa xác minh",
            ]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))
        if not caps_list:
            self.conn_label.setText(
                "Chưa có profile nào được nạp. Thư mục workflows/ hiện chưa có profile đã xác minh."
            )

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
        # state: ok | bad | warn | neutral
        colors = {
            "ok": ("#1f8f5f", "Đang kết nối"),
            "bad": ("#c45a5a", "Chưa kết nối"),
            "warn": ("#d29a3a", "Cần kiểm tra"),
            "neutral": ("#8a93a3", "Chưa kiểm tra"),
        }
        color, label = colors.get(state, colors["neutral"])
        self.status_badge.setText(f"● {label}")
        self.status_badge.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 14px;")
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

    def start_comfy(self) -> None:
        if self._comfy_process is not None and self._comfy_process.state() != QProcess.ProcessState.NotRunning:
            self._set_status("warn", "ComfyUI đang chạy trong app.")
            return
        comfy_dir = self.comfy_dir_edit.text().strip()
        cmd = self.comfy_cmd_edit.text().strip()
        if not comfy_dir:
            self._set_status("bad", "Chưa chọn thư mục ComfyUI (thư mục chứa main.py).")
            return
        if not cmd:
            self._sync_default_comfy_cmd()
            cmd = self.comfy_cmd_edit.text().strip()
        main_py = Path(comfy_dir) / "main.py"
        if not main_py.is_file():
            self._set_status("bad", f"Không thấy main.py trong {comfy_dir}. Hãy chọn đúng thư mục ComfyUI.")
            return
        self._save_comfy_settings()
        try:
            parts = shlex.split(cmd)
        except ValueError as exc:
            self._set_status("bad", f"Lệnh chạy không hợp lệ: {exc}")
            return
        if not parts:
            self._set_status("bad", "Lệnh chạy ComfyUI đang trống.")
            return
        program, args = parts[0], parts[1:]
        proc = QProcess(self)
        proc.setProgram(program)
        proc.setArguments(args)
        proc.setWorkingDirectory(comfy_dir)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(
            lambda: self._append_comfy_log(bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace"))
        )
        proc.readyReadStandardError.connect(
            lambda: self._append_comfy_log(bytes(proc.readAllStandardError()).decode("utf-8", errors="replace"))
        )
        proc.finished.connect(self._on_comfy_finished)
        proc.errorOccurred.connect(self._on_comfy_error)
        proc.start()
        if not proc.waitForStarted(3000):
            self._set_status("bad", "Không khởi động được ComfyUI. Kiểm tra lệnh chạy và Python trong thư mục ComfyUI.")
            self._append_comfy_log("[app] Không khởi động được process.")
            proc.deleteLater()
            return
        self._comfy_process = proc
        self.run_comfy_btn.setEnabled(False)
        self.stop_comfy_btn.setEnabled(True)
        self._append_comfy_log(f"[app] Đã chạy: {cmd} (cwd={comfy_dir})")
        self._set_status("warn", "Đã khởi động ComfyUI. Đợi vài giây rồi bấm Kiểm tra kết nối.")

    def stop_comfy(self) -> None:
        proc = self._comfy_process
        if proc is None or proc.state() == QProcess.ProcessState.NotRunning:
            self._set_status("warn", "ComfyUI không đang chạy.")
            return
        proc.terminate()
        if not proc.waitForFinished(3000):
            proc.kill()
        self._append_comfy_log("[app] Đã dừng ComfyUI.")

    def _on_comfy_finished(self, code: int, _status: object) -> None:
        self.run_comfy_btn.setEnabled(True)
        self.stop_comfy_btn.setEnabled(False)
        self._append_comfy_log(f"[app] ComfyUI thoát (code={code}).")
        if code == 0:
            self._set_status("warn", "ComfyUI đã dừng.")
        else:
            self._set_status("bad", f"ComfyUI thoát với mã lỗi {code}. Xem log bên dưới.")

    def _on_comfy_error(self, _error: object) -> None:
        proc = self._comfy_process
        msg = proc.errorString() if proc is not None else "unknown error"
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
        cmd = f"python main.py --listen 127.0.0.1 --port {port}"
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
            return
        self._load()
        self.conn_label.setText(f"Đã lưu URL ({url}) và nạp lại workflow profiles.")
        self._set_status("warn", f"Đã lưu {url}. Bấm Kiểm tra kết nối để xác nhận ComfyUI đang chạy.")

    def test_connection(self) -> None:
        url = self._normalize_url()
        self.test_btn.setEnabled(False)
        self.conn_label.setText(f"Đang kết nối {url} …")
        self._set_status("warn", f"Đang kiểm tra {url} ...")

        def done(status: EngineStatus) -> None:
            self.test_btn.setEnabled(True)
            if status.reachable:
                gpu = ""
                stats = status.system_stats or {}
                devices = stats.get("devices") or []
                if devices:
                    gpu = f" Thiết bị: {devices[0].get('name', '?')} ({devices[0].get('vram_total', '?')} bytes VRAM)."
                self.conn_label.setText(f"Kết nối thành công ({status.url}).{gpu}")
                self._set_status("ok", f"Đã kết nối {status.url}.{gpu}")
            else:
                self.conn_label.setText(
                    f"Không kết nối được tới {status.url}: {status.detail}. "
                    "Hãy chạy ComfyUI trước, sau đó bấm Kiểm tra kết nối. "
                    "Nếu chưa có ComfyUI, bạn vẫn tạo video được bằng Ảnh → Video (local) hoặc Ghép video."
                )
                self._set_status(
                    "bad",
                    f"Không vào được {status.url}. Lý do: {status.detail}. "
                    "Đây thường là do ComfyUI chưa chạy ở địa chỉ này.",
                )

        def failed(msg: str) -> None:
            self.test_btn.setEnabled(True)
            self.conn_label.setText(f"Lỗi: {msg}")
            self._set_status("bad", f"Lỗi kiểm tra kết nối: {msg}")

        self._worker = run_async(
            check_engine,
            url,
            on_result=safe_callback(self, done),
            on_error=safe_callback(self, failed),
        )

    def on_shown(self) -> None:
        self._load()
        proc = self._comfy_process
        running = proc is not None and proc.state() != QProcess.ProcessState.NotRunning
        self.run_comfy_btn.setEnabled(not running)
        self.stop_comfy_btn.setEnabled(running)
