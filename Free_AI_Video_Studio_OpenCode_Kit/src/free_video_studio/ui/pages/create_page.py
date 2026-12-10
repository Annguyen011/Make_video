"""Tạo nhanh / Chuyển động: one real generation form for every visual mode."""

from __future__ import annotations

import random

from pydantic import ValidationError
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...application.dag import plan_single_clip
from ...domain.errors import StudioError
from ...domain.models import AssetRole, AudioMode, VisualMode
from ...domain.scene import ALLOWED_ROLES, SceneInput
from ..context import AppContext
from ..components import GuidancePanel
from .common import AssetPicker, show_error

MODE_LABELS = {
    VisualMode.T2V: "Văn bản → Video (T2V)",
    VisualMode.I2V: "Ảnh → Video (I2V)",
    VisualMode.AUTO_I2V: "Tự tạo ảnh từ prompt → Video",
    VisualMode.V2V: "Video → Video (V2V)",
    VisualMode.MOTION_TRANSFER: "Chuyển động tham chiếu",
    VisualMode.REFERENCE_TO_VIDEO: "Ảnh tham chiếu → Video",
    VisualMode.FIRST_LAST: "Khung đầu → Khung cuối",
    VisualMode.EXTEND: "Nối dài video",
    VisualMode.T2I: "Văn bản → Ảnh (T2I)",
}

MODE_HINTS = {
    VisualMode.T2V: "Tạo video trực tiếp từ mô tả văn bản.",
    VisualMode.I2V: "Dùng ảnh đầu vào làm khung mở đầu; có thể chạy Ken Burns local nếu chưa có AI.",
    VisualMode.AUTO_I2V: "Tạo ảnh khung đầu từ prompt rồi sinh video; ảnh nhân vật và bối cảnh đều tùy chọn.",
    VisualMode.T2I: "Chỉ tạo ảnh từ prompt, không tạo video.",
}

ROLE_LABELS = {
    AssetRole.START_IMAGE: "Ảnh đầu",
    AssetRole.END_IMAGE: "Ảnh cuối",
    AssetRole.SUBJECT_IMAGE: "Ảnh chủ thể",
    AssetRole.SOURCE_VIDEO: "Video nguồn",
    AssetRole.MOTION_VIDEO: "Video chuyển động",
    AssetRole.REFERENCE_IMAGE: "Ảnh tham chiếu",
    AssetRole.MASK: "Mask",
}

VIDEO_ROLES = {AssetRole.SOURCE_VIDEO, AssetRole.MOTION_VIDEO}


class CreatePage(QWidget):
    tasks_enqueued = Signal()

    def __init__(
        self,
        ctx: AppContext,
        *,
        title: str = "Tạo nhanh",
        default_mode: VisualMode = VisualMode.AUTO_I2V,
        lock_mode: bool = False,
    ) -> None:
        super().__init__()
        self.ctx = ctx
        self.lock_mode = lock_mode
        self.role_pickers: dict[AssetRole, AssetPicker] = {}
        self._variants: list[SceneInput] = []
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.timeout.connect(self.reload)
        layout = QVBoxLayout(self)
        head = QLabel(title)
        head.setObjectName("pageTitle")
        layout.addWidget(head)
        sub = QLabel("Đi theo từng bước; ảnh nhân vật và bối cảnh không bắt buộc.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        content_box = QGroupBox("1 · Nội dung và chuyển động")
        form = QFormLayout(content_box)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.mode = QComboBox()
        for mode in MODE_LABELS:
            self.mode.addItem(MODE_LABELS[mode], mode)
        self.mode.setCurrentIndex(max(0, list(MODE_LABELS).index(default_mode)))
        self.mode.setEnabled(not lock_mode)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        form.addRow("Chế độ", self.mode)
        self.mode_hint = QLabel()
        self.mode_hint.setObjectName("stepHint")
        self.mode_hint.setWordWrap(True)
        form.addRow("", self.mode_hint)
        self.prompt = QTextEdit()
        self.prompt.setPlaceholderText("Mô tả video bạn muốn tạo…")
        self.prompt.setMinimumHeight(90)
        form.addRow("Prompt *", self.prompt)
        self.negative = QLineEdit()
        self.negative.setPlaceholderText("Negative prompt (tùy chọn, nếu engine hỗ trợ)")
        form.addRow("Negative", self.negative)
        self.motion = QLineEdit()
        self.motion.setPlaceholderText("Mô tả chuyển động, camera, nhịp điệu…")
        form.addRow("Motion prompt", self.motion)
        layout.addWidget(content_box)

        self.roles_box = QGroupBox("2 · Ảnh tham chiếu (tùy chọn)")
        self.roles_form = QFormLayout(self.roles_box)
        self.roles_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        layout.addWidget(self.roles_box)

        self.auto_image_box = QGroupBox("Ảnh khung đầu (AUTO I2V)")
        auto_image_form = QFormLayout(self.auto_image_box)
        auto_image_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.image_prompt = QLineEdit()
        self.image_prompt.setPlaceholderText("Để trống: dùng prompt video để tạo ảnh")
        auto_image_form.addRow("Prompt ảnh", self.image_prompt)
        self.image_provider = QComboBox()
        auto_image_form.addRow("Engine tạo ảnh", self.image_provider)
        layout.addWidget(self.auto_image_box)

        settings = QGroupBox("3 · Định dạng video")
        settings_form = QFormLayout(settings)
        settings_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.ratio = QComboBox()
        for label, value in (
            ("Dọc · 9:16 (Shorts/Reels/TikTok)", "9:16"),
            ("Ngang · 16:9 (YouTube)", "16:9"),
            ("Vuông · 1:1", "1:1"),
        ):
            self.ratio.addItem(label, value)
        settings_form.addRow("Khung hình", self.ratio)
        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.5, 120)
        self.duration.setDecimals(1)
        self.duration.setSingleStep(0.5)
        self.duration.setValue(5)
        self.duration.setSuffix(" giây")
        settings_form.addRow("Thời lượng", self.duration)
        self.seed = QLineEdit()
        self.seed.setPlaceholderText("Để trống = seed ngẫu nhiên (được lưu lại)")
        settings_form.addRow("Seed", self.seed)
        self.variants = QSpinBox()
        self.variants.setRange(1, 30)
        settings_form.addRow("Số biến thể", self.variants)
        self.provider = QComboBox()
        self.provider.addItem("Tự động chọn engine phù hợp", "auto")
        settings_form.addRow("Engine", self.provider)
        layout.addWidget(settings)

        self.voice_box = QGroupBox("4 · Âm thanh (tùy chọn)")
        voice_form = QFormLayout(self.voice_box)
        voice_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.narration = QTextEdit()
        self.narration.setPlaceholderText("Lời đọc tiếng Việt cho cảnh…")
        self.narration.setMaximumHeight(70)
        voice_form.addRow("Lời đọc", self.narration)
        self.voice_profile = QComboBox()
        voice_form.addRow("Giọng", self.voice_profile)
        layout.addWidget(self.voice_box)

        self.guidance = GuidancePanel(
            "Kiểm tra trước khi tạo",
            "Chọn chế độ và nhập prompt. T2V không yêu cầu ảnh; ảnh tham chiếu luôn là tùy chọn nếu workflow hỗ trợ.",
            action_text="Thiết lập AI Engine",
            action=self._open_providers,
        )
        layout.addWidget(self.guidance)

        buttons = QHBoxLayout()
        self.generate = QPushButton("Tạo video")
        self.generate.setToolTip("Xếp các bước tạo video vào hàng đợi")
        self.generate.clicked.connect(self._generate)
        buttons.addWidget(self.generate)
        self.refresh = QPushButton("Làm mới engine/giọng")
        self.refresh.setObjectName("secondary")
        self.refresh.clicked.connect(self.reload)
        buttons.addWidget(self.refresh)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.status = QLabel("")
        self.status.setObjectName("hint")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch(1)
        self.reload()

    # -- state ---------------------------------------------------------
    @property
    def current_mode(self) -> VisualMode:
        return self.mode.currentData()

    def reload(self) -> None:
        services = self.ctx.services
        if services is None:
            self.generate.setEnabled(False)
            self.status.setText("Chưa khởi tạo dịch vụ.")
            return
        previous_video_provider = self.provider.currentData()
        previous_voice_profile = self.voice_profile.currentData()
        capabilities = services.providers.all_capabilities()
        video_supported = services.providers.supported_video_modes()
        previous_image_provider = self.image_provider.currentData()
        self.image_provider.clear()
        for provider_id in sorted(services.providers.image):
            try:
                provider = services.providers.image_for(provider_id)
            except StudioError:
                continue
            if VisualMode.T2I in provider.capabilities().modes:
                self.image_provider.addItem(provider.provider_id, provider.provider_id)
        supported = set(video_supported)
        if self.image_provider.count():
            supported.add(VisualMode.T2I)
        if previous_image_provider:
            index = self.image_provider.findData(previous_image_provider)
            if index >= 0:
                self.image_provider.setCurrentIndex(index)

        mode = self.current_mode
        self.mode_hint.setText(
            MODE_HINTS.get(
                mode,
                "Chọn đúng tệp đầu vào theo chế độ; ứng dụng sẽ báo nếu workflow chưa hỗ trợ.",
            )
        )
        mode_ready = mode in supported
        if mode == VisualMode.AUTO_I2V:
            mode_ready = mode in video_supported and self.image_provider.count() > 0
        self.generate.setEnabled(mode_ready)
        self.auto_image_box.setVisible(mode == VisualMode.AUTO_I2V)
        local_only = mode == VisualMode.I2V and not any(
            caps.provider_id != "local.slideshow" and mode in caps.modes
            for caps in capabilities
        )
        if mode_ready:
            self.generate.setToolTip("Xếp các task cần thiết vào hàng đợi")
        else:
            self.generate.setToolTip(
                "Chưa có engine đã xác minh cho chế độ này. Mở AI Models để thiết lập."
            )
        if mode == VisualMode.AUTO_I2V:
            missing_steps = []
            if self.image_provider.count() == 0:
                missing_steps.append("nạp profile tạo ảnh T2I")
            if mode not in video_supported:
                missing_steps.append("nạp workflow video AUTO I2V đã xác minh")
            if missing_steps:
                self.status.setText(
                    "Ảnh đầu vào không bắt buộc; app sẽ tạo ảnh từ prompt. "
                    "Để chạy, hãy " + " và ".join(missing_steps) + " trong AI Models."
                )
            else:
                self.status.setText("")
        elif mode not in supported:
            if mode == VisualMode.I2V:
                self.status.setText(
                    "Chưa có engine AI. Chế độ Ảnh → Video dùng chuyển động Ken Burns local (FFmpeg, không AI)."
                )
            else:
                self.status.setText(
                    "Chế độ này cần engine AI (ComfyUI). Mở AI Models để kết nối, hoặc dùng Ảnh → Video để tạo video local ngay."
                )
        else:
            if local_only:
                self.status.setText(
                    "Đang dùng chế độ local (FFmpeg Ken Burns, không AI). Để tạo AI thật, kết nối ComfyUI trong AI Models."
                )
            else:
                self.status.setText("")
        if mode == VisualMode.I2V and mode_ready and local_only:
            self.guidance.set_content(
                "Có thể tạo video local",
                "Chế độ này dùng FFmpeg tạo chuyển động Ken Burns, không phải sinh video bằng AI. Ảnh đầu vào là bắt buộc.",
            )
            self.guidance.action_button.setVisible(False)
        elif mode_ready:
            self.guidance.set_content(
                "Chế độ đã sẵn sàng",
                "Kiểm tra prompt và các tệp đầu vào. Ảnh không bắt buộc cho T2V; video AI chỉ được tạo khi có workflow phù hợp.",
            )
            self.guidance.action_button.setVisible(False)
        else:
            self.guidance.set_content(
                "Chưa thể tạo bằng chế độ này",
                self.status.text() or "Chưa có workflow đã xác minh cho chế độ đang chọn.",
            )
            self.guidance.action_button.setVisible(True)
        self.provider.clear()
        self.provider.addItem("Tự động chọn engine phù hợp", "auto")
        for caps in capabilities:
            if mode in caps.modes:
                self.provider.addItem(caps.provider_id, caps.provider_id)
        if previous_video_provider:
            index = self.provider.findData(previous_video_provider)
            if index >= 0:
                self.provider.setCurrentIndex(index)
        self.voice_profile.clear()
        self.voice_profile.addItem("Không dùng", None)
        for profile in services.voice.list_profiles():
            if profile.state == "approved":
                self.voice_profile.addItem(f"{profile.kind}: {profile.preset_id or profile.id[:8]}", profile.id)
        if previous_voice_profile:
            index = self.voice_profile.findData(previous_voice_profile)
            if index >= 0:
                self.voice_profile.setCurrentIndex(index)
        has_speech = bool(services.providers.speech)
        self.voice_box.setEnabled(has_speech)
        if not has_speech:
            self.voice_box.setToolTip("Chưa có engine giọng đọc local. Mở Cài đặt/AI Models.")
        self._rebuild_roles()

    def _mode_changed(self) -> None:
        # Debounce reload to avoid repeated provider lookups on rapid mode switches.
        self._reload_timer.start(80)

    def _open_providers(self) -> None:
        window = self.window()
        if hasattr(window, "goto_page"):
            window.goto_page("providers")  # type: ignore[attr-defined]

    def _rebuild_roles(self) -> None:
        while self.roles_form.rowCount():
            self.roles_form.removeRow(0)
        self.role_pickers.clear()
        mode = self.current_mode
        roles = sorted(ALLOWED_ROLES.get(mode, frozenset()), key=lambda r: r.value)
        is_prompt_reference_mode = mode in (VisualMode.T2V, VisualMode.AUTO_I2V)
        self.roles_box.setTitle(
            "Ảnh tham chiếu (tùy chọn)" if is_prompt_reference_mode else "Tệp đầu vào (theo chế độ)"
        )
        for role in roles:
            label = ROLE_LABELS[role]
            if is_prompt_reference_mode:
                if role == AssetRole.SUBJECT_IMAGE:
                    label = "Ảnh nhân vật (tùy chọn)"
                elif role == AssetRole.REFERENCE_IMAGE:
                    label = "Ảnh bối cảnh (tùy chọn)"
            picker = AssetPicker(
                self.ctx,
                kinds=("video",) if role in VIDEO_ROLES else ("image",),
                label=label,
            )
            self.role_pickers[role] = picker
            self.roles_form.addRow(label, picker)
        if not roles:
            self.roles_form.addRow(QLabel("Chế độ này không cần tệp đầu vào."))

    # -- generate ------------------------------------------------------
    def _generate(self) -> None:
        services = self.ctx.services
        if services is None:
            return
        try:
            seed_text = self.seed.text().strip()
            base_seed = int(seed_text) if seed_text else None
            if base_seed is not None and base_seed < 0:
                raise StudioError(
                    __import__(
                        "free_video_studio.domain.errors", fromlist=["ErrorCode"]
                    ).ErrorCode.INVALID_INPUT,
                    "Seed phải >= 0.",
                )
            narration = self.narration.toPlainText().strip()
            voice_id = self.voice_profile.currentData()
            modes: list[SceneInput] = []
            for i in range(self.variants.value()):
                seed = base_seed if base_seed is not None else random.SystemRandom().randint(0, 2**32 - 1)
                if base_seed is not None and self.variants.value() > 1:
                    seed = base_seed + i
                scene = SceneInput(
                    ordinal=i,
                    mode=self.current_mode,
                    prompt=self.prompt.toPlainText(),
                    negative_prompt=self.negative.text().strip() or None,
                    image_prompt=(
                        self.image_prompt.text().strip() or None
                        if self.current_mode == VisualMode.AUTO_I2V
                        else None
                    ),
                    motion_prompt=self.motion.text().strip() or None,
                    asset_roles={
                        role: [picker.asset_id()]  # type: ignore[list-item]
                        for role, picker in self.role_pickers.items()
                        if picker.asset_id()
                    },
                    requested_duration_ms=round(self.duration.value() * 1000),
                    aspect_ratio=self.ratio.currentData(),
                    seed=seed,
                    provider_preference=self.provider.currentData() or "auto",
                    image_profile=(
                        self.image_provider.currentData()
                        if self.current_mode == VisualMode.AUTO_I2V
                        else None
                    ),
                    narration_text=narration or None,
                    voice_profile_id=voice_id,
                    audio_mode=(
                        AudioMode.PRESET if narration and voice_id else AudioMode.NONE
                    ),
                )
                modes.append(scene)
            supported = services.providers.supported_modes()
            entries = []
            for i, scene in enumerate(modes):
                entries.extend(
                    plan_single_clip(
                        scene,
                        supported_modes=supported,
                        speech_available=bool(services.providers.speech),
                        prefix=f"v{i}",
                    )
                )
            created = services.queue.enqueue_plan([e.as_enqueue_dict() for e in entries])
            self._variants = modes
            self.status.setText(
                f"Đã xếp {len(created)} task cho {len(modes)} biến thể. "
                f"Seed: {', '.join(str(s.seed) for s in modes)}. "
                "Theo dõi trong Hàng đợi."
            )
            self.tasks_enqueued.emit()
        except (StudioError, ValidationError, ValueError) as exc:
            show_error(self, exc)
