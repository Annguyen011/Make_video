"""ComfyUI process manager (app-owned process only).

Safety rules:
- Never uses shell=True.
- Never blocks UI thread (QProcess signals/timers only when used from UI).
- Only stops/kills a process started by this manager instance.
- Stores only minimal state (pid/command/args/cwd/log tail) and never stores secrets.
"""

from __future__ import annotations

import os
import shlex
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from .environment import EngineStatus, check_engine


def _normalize_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    for suffix in ("/system_stats", "/prompt", "/queue", "/object_info", "/history"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
            break
    return url


def resolve_python_for_comfy(comfy_dir: Path) -> str:
    """Pick a Python executable for ComfyUI without guessing too much.

    Priority: explicit venv in ComfyUI dir -> python in PATH. We do not install.
    """
    candidates = [
        comfy_dir / ".venv" / "bin" / "python",
        comfy_dir / "venv" / "bin" / "python",
        comfy_dir / ".venv" / "Scripts" / "python.exe",
        comfy_dir / "venv" / "Scripts" / "python.exe",
    ]
    for p in candidates:
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return shutil.which("python3") or shutil.which("python") or "python3"


def build_comfy_args(*, host: str, port: int, extra_args: list[str] | None = None) -> list[str]:
    args = ["main.py", "--listen", host, "--port", str(port)]
    for a in extra_args or []:
        if a:
            args.append(a)
    return args


def parse_comfy_command(command: str) -> list[str]:
    """Extract ComfyUI flags from the editable command without invoking a shell."""
    try:
        parts = shlex.split(command)
    except ValueError as exc:
        raise ValueError(f"Cú pháp lệnh ComfyUI không hợp lệ: {exc}") from exc
    if not parts:
        return []

    script_index = next(
        (index for index, part in enumerate(parts) if Path(part).name == "main.py"),
        None,
    )
    if script_index is None:
        if not parts[0].startswith("-"):
            raise ValueError("Lệnh cần có dạng `python main.py [các cờ ComfyUI]`.")
        command_args = parts
    else:
        command_args = parts[script_index + 1 :]

    result: list[str] = []
    index = 0
    while index < len(command_args):
        arg = command_args[index]
        if arg in ("--listen", "--port"):
            if index + 1 >= len(command_args) or command_args[index + 1].startswith("--"):
                raise ValueError(f"{arg} cần một giá trị.")
            index += 2
            continue
        if arg.startswith("--listen=") or arg.startswith("--port="):
            index += 1
            continue
        result.append(arg)
        index += 1
    return result


@dataclass
class ComfyProcessState:
    running: bool = False
    pid: int | None = None
    command: str = ""
    args: list[str] = field(default_factory=list)
    cwd: str = ""
    started_by_app: bool = False
    last_exit_code: int | None = None
    last_error: str = ""
    log_tail: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "running": self.running,
            "pid": self.pid,
            "command": self.command,
            "args": list(self.args),
            "cwd": self.cwd,
            "started_by_app": self.started_by_app,
            "last_exit_code": self.last_exit_code,
            "last_error": self.last_error,
            "log_tail": list(self.log_tail)[-50:],
        }


class ComfyProcessManager(QObject):
    """Owns at most one ComfyUI QProcess started by this app."""

    log_line = Signal(str)
    state_changed = Signal(object)
    ready_changed = Signal(object)  # EngineStatus

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._proc.readyReadStandardOutput.connect(self._on_ready_read)
        self._proc.readyReadStandardError.connect(self._on_ready_read)
        self._proc.finished.connect(self._on_finished)
        self._proc.errorOccurred.connect(self._on_error)
        self._state = ComfyProcessState()
        self._target_url: str | None = None
        self._readiness_timer = QTimer(self)
        self._readiness_timer.setInterval(1500)
        self._readiness_timer.timeout.connect(self._poll_readiness)
        self._readiness_attempts = 0
        self._max_readiness_attempts = 40  # ~60s
        self._shutting_down = False

    @property
    def process(self) -> QProcess:
        return self._proc

    def state(self) -> ComfyProcessState:
        return self._state

    def is_running(self) -> bool:
        return self._proc.state() != QProcess.ProcessState.NotRunning

    @property
    def shutting_down(self) -> bool:
        return self._shutting_down

    def _append_log(self, line: str) -> None:
        line = line.rstrip("\n")
        if not line:
            return
        # keep log small and avoid leaking obvious secrets/tokens if any appear
        redacted = line
        for marker in ("token=", "api_key=", "Authorization:", "Cookie:"):
            if marker.lower() in redacted.lower():
                redacted = "[redacted sensitive log line]"
                break
        self._state.log_tail.append(redacted)
        if len(self._state.log_tail) > 300:
            self._state.log_tail = self._state.log_tail[-300:]
        self.log_line.emit(redacted)

    def _emit_state(self) -> None:
        self.state_changed.emit(self._state)

    def _capture_pid(self) -> None:
        if self.is_running():
            pid = self._proc.processId()
            self._state.pid = int(pid) if pid else self._state.pid
            self._emit_state()
        elif self._state.started_by_app and self._state.last_exit_code is None and self._proc.error() != QProcess.ProcessError.UnknownError:
            # Process failed fast.
            self._state.running = False
            self._state.last_error = self._proc.errorString()
            self._emit_state()

    def _on_ready_read(self) -> None:
        data = bytes(self._proc.readAllStandardOutput()).decode("utf-8", errors="replace")
        for line in data.splitlines():
            self._append_log(line)

    def _on_error(self, _err) -> None:
        msg = self._proc.errorString()
        self._state.last_error = msg
        self._append_log(f"[app] Lỗi process: {msg}")
        self._emit_state()

    def _on_finished(self, code: int, _status) -> None:
        self._state.running = False
        self._state.pid = None
        self._state.last_exit_code = code
        self._readiness_timer.stop()
        self._append_log(f"[app] ComfyUI thoát (code={code}).")
        self._emit_state()

    def start(
        self,
        *,
        comfy_dir: Path,
        host: str = "127.0.0.1",
        port: int = 8188,
        python_exe: str | None = None,
        extra_args: list[str] | None = None,
        target_url: str | None = None,
    ) -> ComfyProcessState:
        if self._shutting_down:
            raise RuntimeError("ComfyUI process manager đã shutdown.")
        if self.is_running():
            self._append_log("[app] ComfyUI do app quản lý đang chạy; không start thêm.")
            return self._state

        main_py = comfy_dir / "main.py"
        if not main_py.is_file():
            raise FileNotFoundError(f"Không thấy main.py trong {comfy_dir}")

        exe = python_exe or resolve_python_for_comfy(comfy_dir)
        args = build_comfy_args(host=host, port=port, extra_args=extra_args)
        self._target_url = _normalize_url(target_url or f"http://{host}:{port}")
        self._readiness_attempts = 0

        self._proc.setWorkingDirectory(str(comfy_dir))
        # Minimal env; inherit system env (needed for CUDA/ROCm paths) but do not inject secrets.
        env = self._proc.processEnvironment()
        # QProcess uses its own env object; start with current environment.
        from PySide6.QtCore import QProcessEnvironment

        penv = QProcessEnvironment.systemEnvironment()
        # Ensure no accidental proxy breaks loopback health checks inside ComfyUI clients.
        penv.insert("NO_PROXY", os.environ.get("NO_PROXY", "127.0.0.1,localhost,::1"))
        penv.insert("no_proxy", os.environ.get("no_proxy", "127.0.0.1,localhost,::1"))
        self._proc.setProcessEnvironment(penv)

        self._state = ComfyProcessState(
            running=True,
            pid=None,
            command=exe,
            args=args,
            cwd=str(comfy_dir),
            started_by_app=True,
            last_error="",
            log_tail=self._state.log_tail[-100:],
        )
        self._append_log(f"[app] Starting: {exe} {shlex.join(args)} (cwd={comfy_dir})")
        self._proc.start(exe, args)
        # Non-blocking: readiness/errors are reported via signals.
        QTimer.singleShot(500, self._capture_pid)
        QTimer.singleShot(800, self._poll_readiness)
        self._emit_state()
        self._readiness_timer.start()
        return self._state

    def _poll_readiness(self) -> None:
        if not self._target_url:
            self._readiness_timer.stop()
            return
        self._readiness_attempts += 1
        url = self._target_url
        attempt = self._readiness_attempts
        max_attempts = self._max_readiness_attempts

        def work() -> EngineStatus:
            return check_engine(url, timeout=1.5)

        def done(status: EngineStatus) -> None:
            # Ignore stale result if manager was retargeted/stopped.
            if self._target_url != url:
                return
            if status.reachable:
                self._readiness_timer.stop()
                self._append_log(f"[app] ComfyUI sẵn sàng tại {url}.")
                self.ready_changed.emit(status)
                return
            if attempt >= max_attempts:
                self._readiness_timer.stop()
                self._append_log(f"[app] Chưa xác nhận ComfyUI sẵn sàng sau nhiều lần thử: {status.detail}")
                self.ready_changed.emit(status)

        def failed(msg: str) -> None:
            if attempt >= max_attempts and self._target_url == url:
                self._readiness_timer.stop()
                self._append_log(f"[app] Kiểm tra readiness lỗi: {msg}")

        # Avoid blocking UI thread.
        try:
            from ..ui.workers import run_async
            from ..ui.qt_utils import safe_callback

            run_async(work, on_result=safe_callback(self, done), on_error=safe_callback(self, failed))
        except Exception:
            # Fallback: direct check (best effort)
            status = check_engine(url, timeout=1.0)
            done(status)

    def stop(self, *, timeout_ms: int = 3000) -> None:
        if not self.is_running():
            self._append_log("[app] Không có process ComfyUI do app quản lý đang chạy.")
            return
        self._append_log("[app] Đang dừng ComfyUI (terminate)...")
        self._proc.terminate()
        if not self._proc.waitForFinished(timeout_ms):
            self._append_log("[app] ComfyUI không thoát kịp, kill...")
            self._proc.kill()
            if not self._proc.waitForFinished(2000):
                message = "Không dừng được process ComfyUI do app quản lý."
                self._state.last_error = message
                self._append_log(f"[app] LỖI: {message}")

    def shutdown(self) -> None:
        """Called on app exit; only stops app-owned process."""
        self._shutting_down = True
        self._target_url = None
        self._readiness_timer.stop()
        if self.is_running() and self._state.started_by_app:
            self.stop()
