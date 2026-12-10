"""Giọng đọc: preset TTS, clone có consent, duyệt/thu hồi profile, nghe thử."""

from __future__ import annotations

import uuid

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...domain.errors import StudioError
from ...domain.voice import SpeechRequest
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async
from .common import AssetPicker, open_path, show_error


class VoicePage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._profiles = []
        layout = QVBoxLayout(self)
        title = QLabel("Giọng đọc")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.engine_label = QLabel("")
        self.engine_label.setObjectName("muted")
        self.engine_label.setWordWrap(True)
        layout.addWidget(self.engine_label)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Loại", "Preset/ID", "Trạng thái", "Consent"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)

        approve_row = QHBoxLayout()
        self.approve = QPushButton("Duyệt profile đang chọn")
        self.approve.clicked.connect(self._approve)
        self.revoke = QPushButton("Thu hồi profile")
        self.revoke.setObjectName("secondary")
        self.revoke.clicked.connect(self._revoke)
        approve_row.addWidget(self.approve)
        approve_row.addWidget(self.revoke)
        approve_row.addStretch(1)
        layout.addLayout(approve_row)

        consent_box = QGroupBox("Consent (bắt buộc trước khi clone)")
        consent_form = QFormLayout(consent_box)
        self.owner = QLineEdit()
        self.allowed = QLineEdit()
        self.allowed.setPlaceholderText("Mục đích sử dụng cụ thể, ví dụ: video cá nhân của tôi")
        self.attest = QCheckBox("Tôi xác nhận có quyền dùng giọng này")
        create_consent = QPushButton("Tạo consent")
        create_consent.clicked.connect(self._create_consent)
        consent_form.addRow("Chủ giọng", self.owner)
        consent_form.addRow("Mục đích", self.allowed)
        consent_form.addRow("", self.attest)
        consent_form.addRow("", create_consent)
        layout.addWidget(consent_box)

        clone_box = QGroupBox("Tạo giọng clone từ mẫu đã có quyền")
        clone_form = QFormLayout(clone_box)
        self.sample = AssetPicker(ctx, kinds=("audio",), label="Mẫu giọng WAV/MP3")
        self.transcript = QLineEdit()
        self.consent_combo = QComboBox()
        create_clone = QPushButton("Tạo profile clone (chờ duyệt)")
        create_clone.clicked.connect(self._create_clone)
        clone_form.addRow("Mẫu giọng", self.sample)
        clone_form.addRow("Transcript mẫu (nếu backend cần)", self.transcript)
        clone_form.addRow("Consent", self.consent_combo)
        clone_form.addRow("", create_clone)
        layout.addWidget(clone_box)

        preview_box = QGroupBox("Nghe thử")
        preview_form = QFormLayout(preview_box)
        self.preview_text = QTextEdit()
        self.preview_text.setPlainText("Xin chào, đây là câu thử giọng tiếng Việt.")
        self.preview_text.setMaximumHeight(70)
        self.preview_profile = QComboBox()
        speak = QPushButton("Đọc thử")
        speak.clicked.connect(self._preview)
        preview_form.addRow("Nội dung", self.preview_text)
        preview_form.addRow("Giọng", self.preview_profile)
        preview_form.addRow("", speak)
        layout.addWidget(preview_box)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def on_shown(self) -> None:
        self.reload()

    def reload(self) -> None:
        services = self.ctx.services
        if services is None:
            return
        speech_ready = bool(services.providers.speech)
        self.engine_label.setText(
            "Engine giọng đọc: đã sẵn sàng." if speech_ready
            else "Chưa có engine giọng đọc local nào (VieNeu-TTS chưa cấu hình). Không thể tạo/đọc."
        )
        self._profiles = services.voice.list_profiles()
        self.table.setRowCount(len(self._profiles))
        for row, p in enumerate(self._profiles):
            for col, value in enumerate(
                [p.kind, p.preset_id or p.id[:8], p.state, p.consent_id[:8] if p.consent_id else "–"]
            ):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))
        self.consent_combo.clear()
        for c in services.voice.list_consents():
            if c.revoked_at is None:
                self.consent_combo.addItem(f"{c.owner_label or 'không tên'} – {c.scope}", c.id)
        self.preview_profile.clear()
        for p in self._profiles:
            if p.state == "approved":
                self.preview_profile.addItem(f"{p.kind}: {p.preset_id or p.id[:8]}", p.id)

    def _selected_profile(self):
        row = self.table.currentRow()
        if 0 <= row < len(self._profiles):
            return self._profiles[row]
        return None

    def _create_consent(self) -> None:
        try:
            consent = self.ctx.services.voice.create_consent(  # type: ignore[union-attr]
                scope="voice_clone",
                allowed_use=self.allowed.text(),
                attested_by_user=self.attest.isChecked(),
                owner_label=self.owner.text().strip() or None,
            )
        except StudioError as exc:
            show_error(self, exc)
            return
        self.status.setText(f"Đã tạo consent {consent.id[:8]}.")
        self.reload()

    def _create_clone(self) -> None:
        sample_id = self.sample.asset_id()
        consent_id = self.consent_combo.currentData()
        if not sample_id or not consent_id:
            self.status.setText("Cần mẫu giọng và consent.")
            return
        try:
            provider = self.ctx.services.providers.speech_for()  # type: ignore[union-attr]
            profile = self.ctx.services.voice.create_clone_profile(  # type: ignore[union-attr]
                engine_profile_id=provider.provider_id,
                reference_asset_id=sample_id,
                consent_id=consent_id,
                transcript=self.transcript.text().strip() or None,
            )
        except StudioError as exc:
            show_error(self, exc)
            return
        self.status.setText(
            f"Đã tạo profile {profile.id[:8]} ở trạng thái {profile.state}. Nghe thử rồi duyệt trước khi dùng."
        )
        self.reload()

    def _approve(self) -> None:
        profile = self._selected_profile()
        if not profile:
            return
        try:
            self.ctx.services.voice.approve_profile(profile.id)  # type: ignore[union-attr]
            self.reload()
        except StudioError as exc:
            show_error(self, exc)

    def _revoke(self) -> None:
        profile = self._selected_profile()
        if not profile:
            return
        try:
            self.ctx.services.voice.revoke_profile(profile.id)  # type: ignore[union-attr]
            self.reload()
            self.status.setText("Đã thu hồi; các task clone đang chờ bị hủy.")
        except StudioError as exc:
            show_error(self, exc)

    def _preview(self) -> None:
        profile_id = self.preview_profile.currentData()
        if not profile_id:
            self.status.setText("Chưa có profile đã duyệt.")
            return
        services = self.ctx.services
        try:
            provider = services.providers.speech_for()  # type: ignore[union-attr]
            profile = services.voice.get_profile(profile_id)  # type: ignore[union-attr]
            services.voice.assert_can_synthesize(profile_id)  # type: ignore[union-attr]
            request = SpeechRequest(
                text=self.preview_text.toPlainText(),
                preset_id=profile.preset_id if profile.kind == "preset" else None,
                voice_profile_id=profile.id if profile.kind == "clone" else None,
                engine_profile=provider.provider_id,
                reference_asset_id=profile.reference_asset_id,
                transcript=profile.transcript,
            )
        except (StudioError, ValueError) as exc:
            show_error(self, exc if isinstance(exc, StudioError) else ValueError(str(exc)))
            return
        work = self.ctx.layout.root / "jobs" / f"voice_{uuid.uuid4().hex[:8]}"
        self.status.setText("Đang tổng hợp giọng local…")

        def done(result) -> None:
            self.status.setText(f"Đã tạo {result.path.name} ({result.duration_ms} ms).")
            open_path(result.path)

        def failed(msg: str) -> None:
            self.status.setText(f"Lỗi: {msg}")

        run_async(
            provider.synthesize,
            request,
            work_dir=work,
            on_result=safe_callback(self, done),
            on_error=safe_callback(self, failed),
        )
