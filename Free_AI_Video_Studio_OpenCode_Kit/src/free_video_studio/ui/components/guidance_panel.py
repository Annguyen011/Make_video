"""Compact, state-aware next-step panel for page-level guidance."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class GuidancePanel(QFrame):
    def __init__(
        self,
        title: str,
        body: str,
        *,
        action_text: str | None = None,
        action: Callable[[], None] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("guideCard")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(14)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("guideTitle")
        self.body_label = QLabel(body)
        self.body_label.setObjectName("guideText")
        self.body_label.setWordWrap(True)
        text_layout.addWidget(self.title_label)
        text_layout.addWidget(self.body_label)
        layout.addLayout(text_layout, 1)

        self.action_button = QPushButton(action_text or "")
        self.action_button.setVisible(bool(action_text and action))
        if action_text and action:
            self.action_button.setAccessibleName(action_text)
            self.action_button.clicked.connect(action)
        layout.addWidget(self.action_button)

    def set_content(self, title: str, body: str) -> None:
        self.title_label.setText(title)
        self.body_label.setText(body)
