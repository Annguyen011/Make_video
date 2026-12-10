"""Giọng đọc / Voice Studio: TTS, clone có consent, duyệt/thu hồi profile, nghe thử.

Voicebox lifecycle is managed centrally by VoiceboxService (started automatically
when Make_video launches). This page only reports state and offers install /
repair / restart actions when needed.
"""

from __future__ import annotations

import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...application.voicebox_service import VoiceboxService
from ...domain.errors import StudioError
from ...domain.voice import SpeechRequest
from ..context import AppContext
from ..qt_utils import safe_callback
from ..workers import run_async
from ..components import GuidancePanel
from .common import AssetPicker, open_path, show_error


def _state_label(state: str) -> str:
    labels = {
        "NOT_INSTALLED": "Chưa cài Voicebox",
        "INSTALLING": "Đang cài đặt...",
        "REPAIRING": "Đang sửa cài đặt...",
        "STARTING": "Đang khởi động...",
        "DOWNLOADING_MODEL": "Đang tải model...",
        "READY": "Sẵn sàng",
        "BUSY": "Đang xử lý...",
        "DEGRADED": "Hoạt động bị hạn chế",
        "STOPPED": "Đã dừng",
        "FAILED": "Thất bại",
    }
    return labels.get(state, state)


class VoicePage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._profiles = []
        self._voicebox_service: VoiceboxService | None = ctx.extras.get("voicebox_service")
        self._voicebox_auto_ensured = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        title = QLabel("Voice Studio")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        self.engine_label = QLabel("")
        self.engine_label.setObjectName("muted")
        self.engine_label.setWordWrap(True)
        layout.addWidget(self.engine_label)

        # ---- Voicebox engine status panel ----
        engine_box = QGroupBox("Voicebox local (miễn phí, được Make_video quản lý)")
        eform = QFormLayout(engine_box)

        self.voicebox_status_row = QHBoxLayout()
        self.voicebox_status_icon = QLabel("●")
        self.voicebox_status_icon.setObjectName("voiceboxStatusIcon")
        self.voicebox_status_text = QLabel("Đang kiểm tra Voicebox…")
        self.voicebox_status_text.setObjectName("muted")
        self.voicebox_status_row.addWidget(self.voicebox_status_icon)
        self.voicebox_status_row.addWidget(self.voicebox_status_text, 1)
        eform.addRow("Trạng thái", self.voicebox_status_row)

        self.voicebox_progress = QProgressBar()
        self.voicebox_progress.setRange(0, 100)
        self.voicebox_progress.setValue(0)
        self.voicebox_progress.setVisible(False)
        eform.addRow("Tiến độ", self.voicebox_progress)

        btn_row = QHBoxLayout()
        self.install_voicebox = QPushButton("Cài Voicebox")
        self.install_voicebox.setObjectName("secondary")
        self.install_voicebox.clicked.connect(self._install_voicebox)
        self.start_voicebox = QPushButton("Khởi động Voicebox")
        self.start_voicebox.clicked.connect(self._start_voicebox)
        self.repair_voicebox = QPushButton("Sửa cài đặt")
        self.repair_voicebox.setObjectName("secondary")
        self.repair_voicebox.clicked.connect(self._repair_voicebox)
        self.stop_voicebox = QPushButton("Dừng Voicebox")
        self.stop_voicebox.setObjectName("secondary")
        self.stop_voicebox.clicked.connect(self._stop_voicebox)
        self.save_voicebox = QPushButton("Lưu URL")
        self.save_voicebox.setObjectName("secondary")
        self.save_voicebox.clicked.connect(self._save_voicebox)
        self.refresh_voices = QPushButton("Làm mới giọng")
        self.refresh_voices.setObjectName("secondary")
        self.refresh_voices.clicked.connect(self._refresh_voices)
        for b in (self.install_voicebox, self.start_voicebox, self.stop_voicebox, self.save_voicebox, self.refresh_voices, self.repair_voicebox):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        eform.addRow("", btn_row)

        layout.addWidget(engine_box)

        # ---- Voice list ----
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Loại", "Preset/ID", "Trạng thái", "Consent"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)

        # ---- Consent ----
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

        # ---- Clone ----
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

        # ---- Preview ----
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
        layout.addStretch(1)

        # Wire VoiceboxService signals if available.
        if self._voicebox_service is not None:
            self._voicebox_service.state_changed.connect(self._on_voicebox_state)
            self._voicebox_service.url_changed.connect(self._on_voicebox_url)
            self._voicebox_service.log_line.connect(self._on_voicebox_log)

    # -- Voicebox lifecycle ------------------------------------------------

    def on_shown(self) -> None:
        self.reload()
        if self._voicebox_service is not None and not self._voicebox_auto_ensured:
            self._voicebox_auto_ensured = True
            self._refresh_voicebox_ui()

    def _refresh_voicebox_ui(self) -> None:
        if self._voicebox_service is None:
            return
        state = self._voicebox_service.state()
        detail = self._voicebox_service.detail()
        error = self._voicebox_service.error()

        self.install_voicebox.setVisible(state in ("NOT_INSTALLED", "FAILED"))
        self.repair_voicebox.setVisible(state in ("FAILED",))
        self.start_voicebox.setVisible(state in ("STOPPED", "FAILED", "NOT_INSTALLED"))
        self.stop_voicebox.setVisible(state == "READY")
        self.save_voicebox.setVisible(True)
        self.refresh_voices.setVisible(state == "READY")

        if state == "INSTALLING":
            self.voicebox_progress.setVisible(True)
            self.voicebox_progress.setRange(0, 100)
            self.voicebox_status_icon.setText("⟳")
            self.voicebox_status_text.setText(detail or "Đang cài đặt Voicebox…")
            self.voicebox_status_icon.setObjectName("voiceboxStatusIcon")
            self.voicebox_status_text.setObjectName("muted")
        elif state == "STARTING":
            self.voicebox_progress.setVisible(True)
            self.voicebox_progress.setRange(0, 0)  # busy
            self.voicebox_status_icon.setText("⟳")
            self.voicebox_status_text.setText(detail or "Đang khởi động Voicebox…")
        elif state == "READY":
            self.voicebox_progress.setVisible(False)
            self.voicebox_status_icon.setText("●")
            self.voicebox_status_icon.setObjectName("voiceboxStatusOk")
            self.voicebox_status_text.setText(f"Sẵn sàng tại {self._voicebox_service.base_url()}" + (f" — {detail}" if detail else ""))
            self.voicebox_status_text.setObjectName("muted")
        elif state == "FAILED":
            self.voicebox_progress.setVisible(False)
            self.voicebox_status_icon.setText("✕")
            self.voicebox_status_icon.setObjectName("voiceboxStatusBad")
            self.voicebox_status_text.setText(f"Thất bại: {error or detail or 'không rõ lỗi'}")
            self.voicebox_status_text.setObjectName("muted")
        else:
            self.voicebox_progress.setVisible(False)
            self.voicebox_status_icon.setText("○")
            self.voicebox_status_text.setText(detail or state)

        self.engine_label.setText(
            f"Engine giọng đọc: {_state_label(state)}"
            + (f" · {detail}" if detail and state == "READY" else "")
        )

    def _on_voicebox_state(self, state: str, detail: str, error: str) -> None:
        self._refresh_voicebox_ui()
        if state == "READY":
            self.status.setText("Voicebox đã sẵn sàng. Bấm Làm mới giọng.")
            self.reload()
        elif state == "FAILED":
            self.status.setText(f"Voicebox lỗi: {error or detail}")

    def _on_voicebox_url(self, url: str) -> None:
        self.status.setText(f"Voicebox đang chạy tại {url}.")

    def _on_voicebox_log(self, line: str) -> None:
        # Keep the UI log lightweight — only the last line is shown in status.
        pass

    def _install_voicebox(self) -> None:
        if self._voicebox_service is None:
            self.status.setText("Voicebox service chưa sẵn sàng.")
            return
        self.status.setText("Đang cài Voicebox local (có thể mất vài phút, cần mạng để tải gói ML)...")
        self.install_voicebox.setEnabled(False)
        self._voicebox_service.install(cpu_only=True)
        # State changes come back via signal.

    def _start_voicebox(self) -> None:
        if self._voicebox_service is None:
            self.status.setText("Voicebox service chưa sẵn sàng.")
            return
        self.status.setText("Đang khởi động Voicebox local...")
        self.start_voicebox.setEnabled(False)
        self._voicebox_service.start(install_if_missing=True)

    def _repair_voicebox(self) -> None:
        if self._voicebox_service is None:
            self.status.setText("Voicebox service chưa sẵn sàng.")
            return
        self.status.setText("Đang sửa cài đặt Voicebox...")
        self.repair_voicebox.setEnabled(False)
        self._voicebox_service.repair()

    def _stop_voicebox(self) -> None:
        if self._voicebox_service is None:
            return
        try:
            self._voicebox_service.stop()
            self.voicebox_status_text.setText("Đã dừng Voicebox.")
            self.status.setText("Đã dừng Voicebox.")
        except Exception as exc:
            self.status.setText(f"Lỗi dừng Voicebox: {exc}")

    def _save_voicebox(self, silent: bool = False) -> None:
        from ...infrastructure.db.repositories import set_setting
        url = "http://127.0.0.1:17493"
        with self.ctx.db.session() as session:
            set_setting(session, "voicebox_url", url)
        reload_speech = self.ctx.extras.get("reload_speech")
        if callable(reload_speech):
            reload_speech()
        if not silent:
            self.status.setText(f"Đã lưu Voicebox URL: {url}. Đang làm mới danh sách giọng...")
            self.reload()

    def _refresh_voices(self) -> None:
        services = self.ctx.services
        if services is None:
            return
        try:
            provider = services.providers.speech_for()
            if hasattr(provider, "_voices_cache"):
                provider._voices_cache = []
        except Exception:
            pass
        self.reload()
        self.status.setText("Đã làm mới danh sách giọng.")

    # -- voices / consent / clone (same logic as before, using service for provider) --

    def reload(self) -> None:
        services = self.ctx.services
        if services is None:
            return
        speech_ready = bool(services.providers.speech)
        provider_name = ""
        remote_voices = []
        if speech_ready:
            try:
                provider = services.providers.speech_for()
                provider_name = getattr(provider, "provider_id", "speech")
                remote_voices = provider.list_voices() if hasattr(provider, "list_voices") else []
            except Exception:
                speech_ready = False
        if speech_ready:
            extra = f" ({provider_name})"
            if remote_voices:
                extra += f" · {len(remote_voices)} giọng có sẵn"
            self.engine_label.setText(
                "Engine giọng đọc: đã sẵn sàng" + extra + ". "
                "Có thể dùng giọng preset/clone từ engine. Với Voicebox, chọn giọng ở mục Nghe thử."
            )
        else:
            self.engine_label.setText(
                "Chưa có engine giọng đọc local. Cách miễn phí khuyến nghị: cài/chạy Voicebox "
                "(https://github.com/jamiepine/voicebox), để URL mặc định http://127.0.0.1:17493, "
                "rồi bấm Lưu URL Voicebox. Bạn vẫn có thể quản lý consent/profile ở đây."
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
        # Remote preset voices are always listable; cloned voices only when
        # matched by an approved local profile. Local approved profiles are
        # listed separately under their own key.
        approved_ids = {
            str(p.preset_id or p.id) for p in self._profiles if p.state == "approved"
        }
        for v in remote_voices:
            vid = str(v.get("id") or "")
            name = str(v.get("name") or vid)
            kind = str(v.get("kind") or "preset")
            if not vid:
                continue
            if kind == "preset" or vid in approved_ids:
                self.preview_profile.addItem(f"[Engine] {kind}: {name}", f"remote::{vid}")
        for p in self._profiles:
            if p.state == "approved":
                self.preview_profile.addItem(f"[Local] {p.kind}: {p.preset_id or p.id[:8]}", f"local::{p.id}")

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
        services = self.ctx.services
        try:
            provider = services.providers.speech_for()  # type: ignore[union-attr]
        except Exception as exc:
            self.status.setText(f"Lỗi: {exc}")
            return
        # Nếu dùng Voicebox local, tự động đảm bảo server đang chạy trước khi tạo clone.
        if getattr(provider, "provider_id", "") == "voicebox.local" and self._voicebox_service is not None:
            if not (self._voicebox_service.manager.is_running() or self._voicebox_service.manager.health_ok()):
                self.status.setText("Đang khởi động Voicebox trước khi tạo giọng clone...")
                self.start_voicebox.setEnabled(False)

                def work() -> str:
                    return self._voicebox_service.manager.ensure_running(install_if_missing=True)

                def done(_base_url: str) -> None:
                    self.start_voicebox.setEnabled(True)
                    self._do_create_clone(provider, sample_id, consent_id)

                def err(msg: str) -> None:
                    self.start_voicebox.setEnabled(True)
                    self.status.setText(f"Không khởi động được Voicebox: {msg}")

                run_async(work, on_result=safe_callback(self, done), on_error=safe_callback(self, err))
                return
        self._do_create_clone(provider, sample_id, consent_id)

    def _do_create_clone(self, provider, sample_id: str, consent_id: str) -> None:
        try:
            profile = self.ctx.services.voice.create_clone_profile(  # type: ignore[union-attr]
                engine_profile_id=provider.provider_id,
                reference_asset_id=sample_id,
                consent_id=consent_id,
                transcript=self.transcript.text().strip() or None,
            )
            remote_note = ""
            if getattr(provider, "provider_id", "") == "voicebox.local" and hasattr(provider, "create_profile"):
                ref = self.ctx.services.assets.get(sample_id)  # type: ignore[union-attr]
                name = f"MakeVideo Clone {profile.id[:8]}"
                remote_id = provider.create_profile(name, description="Created from Make_video", language="en")
                provider.add_sample(remote_id, ref.absolute_path, self.transcript.text().strip() or "Xin chào, đây là mẫu giọng.")
                with self.ctx.db.session() as session:
                    from ...infrastructure.db.models import VoiceProfile as VP
                    row = session.get(VP, profile.id)
                    if row is not None:
                        row.preset_id = remote_id
                        row.state = "approved"
                remote_note = f" Đã tạo giọng Voicebox ({remote_id[:8]})."
        except StudioError as exc:
            show_error(self, exc)
            return
        self.status.setText(
            f"Đã tạo profile {profile.id[:8]}.{remote_note} Bạn có thể bấm Làm mới giọng và đọc thử."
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
        selected = self.preview_profile.currentData()
        if not selected:
            self.status.setText("Chưa chọn giọng. Nếu dùng Voicebox, bấm Làm mới giọng.")
            return
        services = self.ctx.services
        try:
            provider = services.providers.speech_for()  # type: ignore[union-attr]
        except Exception as exc:
            self.status.setText(f"Lỗi: {exc}")
            return
        # Nếu dùng Voicebox local, tự động đảm bảo server đang chạy trước khi tổng hợp.
        if getattr(provider, "provider_id", "") == "voicebox.local" and self._voicebox_service is not None:
            if not (self._voicebox_service.manager.is_running() or self._voicebox_service.manager.health_ok()):
                self.status.setText("Đang khởi động Voicebox trước khi đọc thử...")
                self.start_voicebox.setEnabled(False)

                def work() -> str:
                    return self._voicebox_service.manager.ensure_running(install_if_missing=True)

                def done(_base_url: str) -> None:
                    self.start_voicebox.setEnabled(True)
                    self._do_preview(provider)

                def err(msg: str) -> None:
                    self.start_voicebox.setEnabled(True)
                    self.status.setText(f"Không khởi động được Voicebox: {msg}")

                run_async(work, on_result=safe_callback(self, done), on_error=safe_callback(self, err))
                return
        self._do_preview(provider)

    def _do_preview(self, provider) -> None:
        selected = str(self.preview_profile.currentData())
        services = self.ctx.services
        if selected.startswith("remote::"):
            voice_id = selected.removeprefix("remote::")
            request = SpeechRequest(
                text=self.preview_text.toPlainText(),
                preset_id=voice_id,
                voice_profile_id=None,
                engine_profile=provider.provider_id,
            )
        else:
            profile_id = selected.removeprefix("local::")
            profile = services.voice.get_profile(profile_id)  # type: ignore[union-attr]
            services.voice.assert_can_synthesize(profile_id)  # type: ignore[union-attr]
            ref_path = None
            if profile.reference_asset_id:
                ref_path = str(services.assets.get(profile.reference_asset_id).absolute_path)  # type: ignore[union-attr]
            request = SpeechRequest(
                text=self.preview_text.toPlainText(),
                preset_id=profile.preset_id if profile.kind == "preset" else None,
                voice_profile_id=None if profile.kind == "preset" else profile.id,
                engine_profile=provider.provider_id,
                reference_asset_id=ref_path,
                transcript=profile.transcript,
            )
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
