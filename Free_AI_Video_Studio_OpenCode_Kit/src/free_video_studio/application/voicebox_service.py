"""Centralized Voicebox lifecycle service for Make_video.

Manages Voicebox installation, startup, health monitoring, and shutdown at
the application level. Emits Qt signals so the UI can react to state changes
without blocking the main thread.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

from .voicebox_manager import VoiceboxManager, VoiceboxServiceState


class VoiceboxService(QObject):
    """Application-level Voicebox lifecycle manager.

    Signals:
        state_changed: emitted when the Voicebox service state changes.
        url_changed: emitted when the base URL changes (after start).
        log_line: emitted for each new log line.
    """

    state_changed = Signal(str, str, str)  # state, detail, error
    url_changed = Signal(str)
    log_line = Signal(str)

    def __init__(self, root_dir: Path, port: int = 17493) -> None:
        super().__init__()
        self.manager = VoiceboxManager(root_dir, port=port)
        self.manager.add_startup_callback(self._on_manager_state)
        self._auto_started = False

    # -- lifecycle ---------------------------------------------------------

    def _on_manager_state(self, state: str, detail: str, error: str | None) -> None:
        self.state_changed.emit(state, detail, error or "")
        if state == VoiceboxServiceState.READY:
            self.url_changed.emit(self.manager.base_url)

    def is_installed(self) -> bool:
        return self.manager.state_obj.is_installed

    def is_running(self) -> bool:
        return self.manager.is_running()

    def is_ready(self) -> bool:
        return self.manager.lifecycle.state == VoiceboxServiceState.READY

    def state(self) -> str:
        return self.manager.lifecycle.state

    def detail(self) -> str:
        return self.manager.lifecycle.detail

    def error(self) -> Optional[str]:
        return self.manager.lifecycle.error

    def base_url(self) -> str:
        return self.manager.base_url

    def tail_logs(self, limit: int = 80) -> list[str]:
        return self.manager.tail_logs(limit)

    # -- async operations --------------------------------------------------

    def install(self, *, cpu_only: bool = True) -> None:
        from ..ui.workers import run_async
        from ..ui.qt_utils import safe_callback

        def work() -> None:
            self.manager.install(cpu_only=cpu_only)

        def done(_: None) -> None:
            self.manager.state_obj.add_log("[app] Cài đặt hoàn tất.")

        def err(msg: str) -> None:
            self.state_changed.emit(
                VoiceboxServiceState.FAILED, "", msg
            )

        run_async(work, on_result=safe_callback(self, done), on_error=safe_callback(self, err))

    def repair(self) -> None:
        from ..ui.workers import run_async
        from ..ui.qt_utils import safe_callback

        def work() -> None:
            self.manager.repair()

        def done(_: None) -> None:
            self.state_changed.emit(
                VoiceboxServiceState.READY, "Sửa cài đặt xong.", None
            )

        def err(msg: str) -> None:
            self.state_changed.emit(VoiceboxServiceState.FAILED, "", msg)

        run_async(work, on_result=safe_callback(self, done), on_error=safe_callback(self, err))

    def start(self, *, install_if_missing: bool = True) -> None:
        """Start Voicebox asynchronously. Safe to call from the UI thread."""
        from ..ui.workers import run_async
        from ..ui.qt_utils import safe_callback

        def work() -> str:
            return self.manager.ensure_running(install_if_missing=install_if_missing)

        def done(base_url: str) -> None:
            self._auto_started = True
            self.url_changed.emit(base_url)
            self.state_changed.emit(
                VoiceboxServiceState.READY, "Voicebox sẵn sàng.", None
            )

        def err(msg: str) -> None:
            self.state_changed.emit(
                VoiceboxServiceState.FAILED, "", msg
            )

        run_async(work, on_result=safe_callback(self, done), on_error=safe_callback(self, err))

    def stop(self) -> None:
        from ..ui.workers import run_async
        from ..ui.qt_utils import safe_callback

        def work() -> None:
            self.manager.stop()

        def done(_: None) -> None:
            self.state_changed.emit(
                VoiceboxServiceState.STOPPED, "Voicebox đã dừng.", None
            )

        def err(msg: str) -> None:
            self.state_changed.emit(VoiceboxServiceState.FAILED, "", msg)

        run_async(work, on_result=safe_callback(self, done), on_error=safe_callback(self, err))

    def auto_start(self) -> None:
        """Called once during app bootstrap. Starts Voicebox if installed,
        or marks as NOT_INSTALLED so the UI can offer installation."""
        if self._auto_started:
            return
        if self.manager.is_running() or self.manager.health_ok():
            self._auto_started = True
            return
        if self.manager.state_obj.is_installed:
            self.start(install_if_missing=False)
        else:
            self.manager.lifecycle.set(
                VoiceboxServiceState.NOT_INSTALLED,
                "Voicebox chưa được cài. Bấm Cài để bắt đầu.",
            )
            self._notify_state()
        self._auto_started = True

    def _notify_state(self) -> None:
        s = self.manager.lifecycle
        self.state_changed.emit(s.state, s.detail, s.error or "")

    def shutdown(self) -> None:
        """Clean shutdown. Called when the main window closes."""
        try:
            self.manager.stop()
        except Exception:
            pass
