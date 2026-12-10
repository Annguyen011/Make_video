"""Global toast/snackbar notification system — lightweight, auto-dismissing.

Performance-first: simple QLabel-based toasts stacked at bottom-right,
no heavy animations, auto-dismiss via QTimer. Integrated into MainWindow
via NotificationManager.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QPoint, QPropertyAnimation, QRect, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..design_system import tokens_for


@dataclass(frozen=True)
class Toast:
    message: str
    level: str = "info"  # info | success | warning | error
    duration_ms: int = 4000


class ToastWidget(QFrame):
    """Single toast notification — no animation, just show/hide with timer."""

    def __init__(self, toast: Toast, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("toastWidget")
        self.setFixedWidth(340)
        self._toast = toast

        t = tokens_for("dark")

        level_colors = {
            "info": t.information,
            "success": t.status_ok,
            "warning": t.warning,
            "error": t.status_error,
        }
        accent = level_colors.get(toast.level, t.information)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        icon = QLabel({"info": "ℹ", "success": "✓", "warning": "⚠", "error": "✕"}.get(toast.level, "ℹ"))
        icon.setFixedSize(16, 16)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(
            f"color: {accent}; font-weight: 700; font-size: 14px; background: transparent; border: none;"
        )
        layout.addWidget(icon)

        self.msg = QLabel(toast.message)
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet(f"color: {t.text}; font-size: 13px; background: transparent; border: none;")
        layout.addWidget(self.msg, 1)

        close_btn = QPushButton("×")
        close_btn.setFixedSize(20, 20)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(
            f"color: {t.secondary_text}; font-size: 16px; font-weight: 700; "
            f"background: transparent; border: none; padding: 0;"
        )
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)

        self.setStyleSheet(
            f"""
            #toastWidget {{
                background: {t.input};
                border: 1px solid {t.border};
                border-left: 3px solid {accent};
                border-radius: 6px;
                color: {t.text};
            }}
            """
        )


class NotificationManager:
    """Manages a stack of toast notifications shown in the main window.

    Toasts appear at the bottom-right of the parent widget and auto-dismiss.
    Only a QVBoxLayout container + QTimer per toast — minimal overhead.
    """

    def __init__(self, parent: QWidget) -> None:
        self._parent = parent
        self._container: Optional[QWidget] = None
        self._layout: Optional[QVBoxLayout] = None
        self._toasts: list[ToastWidget] = []
        self._max_visible = 5
        self._create_container()

    def _create_container(self) -> None:
        if self._container is not None:
            return
        self._container = QWidget(self._parent)
        self._container.setObjectName("toastContainer")
        self._container.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        layout = QVBoxLayout(self._container)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        self._layout = layout
        self._container.hide()

    def show(self, message: str, level: str = "info", duration_ms: int = 4000) -> None:
        if self._layout is None:
            self._create_container()
        toast = Toast(message=message, level=level, duration_ms=duration_ms)
        widget = ToastWidget(toast, self._container)
        self._toasts.append(widget)
        if self._layout is not None:
            self._layout.addWidget(widget)
        self._container.show()
        QTimer.singleShot(0, lambda: self._reposition())

        # Auto-dismiss
        QTimer.singleShot(duration_ms, lambda: self._dismiss(widget))

    def info(self, message: str, duration_ms: int = 4000) -> None:
        self.show(message, "info", duration_ms)

    def success(self, message: str, duration_ms: int = 4000) -> None:
        self.show(message, "success", duration_ms)

    def warning(self, message: str, duration_ms: int = 5000) -> None:
        self.show(message, "warning", duration_ms)

    def error(self, message: str, duration_ms: int = 6000) -> None:
        self.show(message, "error", duration_ms)

    def _dismiss(self, widget: ToastWidget) -> None:
        if widget in self._toasts:
            self._toasts.remove(widget)
        if self._layout is not None:
            self._layout.removeWidget(widget)
        widget.deleteLater()
        QTimer.singleShot(0, lambda: self._reposition())
        if not self._toasts and self._container is not None:
            self._container.hide()

    def _reposition(self) -> None:
        if self._container is None or self._parent is None:
            return
        # Pin container to bottom-right of parent
        p_size = self._parent.size()
        c_size = self._container.sizeHint()
        self._container.resize(p_size.width(), c_size.height())
        self._container.move(0, 0)
        # Keep container within parent bounds
        if self._container.width() > p_size.width():
            self._container.setFixedWidth(p_size.width())

    def clear(self) -> None:
        while self._toasts:
            widget = self._toasts.pop(0)
            if self._layout is not None:
                self._layout.removeWidget(widget)
            widget.deleteLater()
        if self._container is not None:
            self._container.hide()
