"""Tạo ảnh: real ComfyUI T2I when a verified profile is configured."""

from __future__ import annotations

import uuid
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...domain.errors import StudioError
from ...domain.models import AssetKind
from ...infrastructure.providers.base import ImageRequest
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async
from ..components import GuidancePanel
from .common import ImagePreview, show_error


class ImagePage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._last_path: Path | None = None
        layout = QVBoxLayout(self)
        title = QLabel("Tạo ảnh")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(GuidancePanel(
            "Hướng dẫn Tạo ảnh",
            "Nhập prompt mô tả ảnh > chọn tỷ lệ/seed > chọn profile T2I (ComfyUI). "
            "Cần ComfyUI đang chạy và workflow T2I đã được nạp trong AI Engine. "
            "Nếu chưa có engine, dùng Thư viện để import ảnh có sẵn.",
            action_text="Mở AI Engine",
            action=lambda: self.window().goto_page("providers") if hasattr(self.window(), "goto_page") else None,
        ))
        row = QHBoxLayout()
        left = QVBoxLayout()
        form = QFormLayout()
        self.prompt = QTextEdit()
        self.prompt.setPlaceholderText("Mô tả ảnh muốn tạo…")
        self.prompt.setMinimumHeight(100)
        form.addRow("Prompt *", self.prompt)
        self.negative = QLineEdit()
        form.addRow("Negative", self.negative)
        self.ratio = QComboBox()
        self.ratio.addItems(["9:16", "16:9", "1:1"])
        form.addRow("Tỷ lệ", self.ratio)
        self.seed = QLineEdit()
        self.seed.setPlaceholderText("Để trống = ngẫu nhiên")
        form.addRow("Seed", self.seed)
        self.profile = QComboBox()
        form.addRow("Profile T2I", self.profile)
        left.addLayout(form)
        self.generate = QPushButton("Tạo ảnh")
        self.generate.clicked.connect(self._generate)
        left.addWidget(self.generate)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        left.addWidget(self.status)
        left.addStretch(1)
        row.addLayout(left, 2)
        self.preview = ImagePreview()
        row.addWidget(self.preview, 1)
        layout.addLayout(row, 1)

    def on_shown(self) -> None:
        self.profile.clear()
        if self.ctx.services is None:
            return
        for caps in self.ctx.services.providers.all_capabilities():
            if any(m.value == "t2i" for m in caps.modes):
                self.profile.addItem(caps.provider_id, caps.provider_id)
        ready = self.profile.count() > 0
        self.generate.setEnabled(ready)
        if not ready:
            self.status.setText(
                "Chưa có profile T2I đã xác minh. Mở AI Models để nạp workflow FLUX/SDXL thật."
            )

    def _generate(self) -> None:
        if self.ctx.services is None:
            return
        try:
            provider = self.ctx.services.providers.image_for(self.profile.currentData())
        except StudioError as exc:
            show_error(self, exc)
            return
        seed_text = self.seed.text().strip()
        seed = int(seed_text) if seed_text else None
        width, height = 1024, 1024
        ratio = self.ratio.currentText()
        if ratio == "9:16":
            width, height = 768, 1024
        elif ratio == "16:9":
            width, height = 1024, 768
        work = self.ctx.layout.root / "jobs" / f"image_{uuid.uuid4().hex[:8]}"
        self.generate.setEnabled(False)
        self.status.setText("Đang tạo ảnh bằng engine local…")

        def done(result) -> None:
            self.generate.setEnabled(True)
            asset = self.ctx.services.assets.register_generated_file(  # type: ignore[union-attr]
                result.path,
                kind=AssetKind.IMAGE,
                origin_meta={
                    "provider_id": provider.provider_id,
                    "seed": result.metadata.get("seed"),
                    **result.metadata,
                },
            )
            self._last_path = asset.absolute_path
            self.preview.show_path(asset.absolute_path)
            self.status.setText(f"Xong: {asset.relative_path} ({result.width}x{result.height}).")

        def failed(msg: str) -> None:
            self.generate.setEnabled(True)
            self.status.setText(f"Lỗi: {msg}")

        run_async(
            provider.generate,
            ImageRequest(
                prompt=self.prompt.toPlainText(),
                negative_prompt=self.negative.text().strip() or None,
                width=width,
                height=height,
                seed=seed,
                profile_id=self.profile.currentData(),
            ),
            work_dir=work,
            on_result=safe_callback(self, done),
            on_error=safe_callback(self, failed),
        )
