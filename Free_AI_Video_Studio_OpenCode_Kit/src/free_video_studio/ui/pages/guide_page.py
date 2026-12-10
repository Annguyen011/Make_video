"""Trang hướng dẫn sử dụng Make_video: hình ảnh, bước số, thao tác nhanh."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..context import AppContext
from .common import open_path, page_title, open_url


def _section(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("guideSection")
    return label


def _step(num: str, title: str, body: str) -> QFrame:
    card = QFrame()
    card.setObjectName("guideStepCard")
    layout = QHBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(14)

    number = QLabel(num)
    number.setObjectName("guideStepNumber")
    number.setFixedSize(32, 32)
    number.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(number)

    text = QVBoxLayout()
    text.setSpacing(4)
    t = QLabel(title)
    t.setObjectName("guideStepTitle")
    b = QLabel(body)
    b.setObjectName("guideStepBody")
    b.setWordWrap(True)
    text.addWidget(t)
    text.addWidget(b)
    layout.addLayout(text, 1)
    return card


def _callout(kind: str, title: str, body: str) -> QFrame:
    card = QFrame()
    card.setObjectName("guideCallout")
    card.setProperty("calloutKind", kind)
    layout = QHBoxLayout(card)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(10)

    icon = QLabel(kind)
    icon.setObjectName("guideCalloutIcon")
    icon.setFixedSize(24, 24)
    icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(icon)

    text = QVBoxLayout()
    text.setSpacing(3)
    t = QLabel(title)
    t.setObjectName("guideCalloutTitle")
    b = QLabel(body)
    b.setObjectName("guideCalloutBody")
    b.setWordWrap(True)
    text.addWidget(t)
    text.addWidget(b)
    layout.addLayout(text, 1)
    return card


def _quick_row(ctx: AppContext, items: list[tuple[str, str, str]]) -> QFrame:
    card = QFrame()
    card.setObjectName("guideQuickCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)

    row = QHBoxLayout()
    row.setSpacing(10)
    for label, tooltip, key in items:
        btn = QPushButton(label)
        btn.setObjectName("guideQuickBtn")
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda k=key, w=card.window(): _go(w, k))
        row.addWidget(btn)
    row.addStretch(1)
    layout.addLayout(row)
    return card


def _go(window: QWidget | None, key: str) -> None:
    if window is None:
        return
    mw = window.window()
    if hasattr(mw, "goto_page"):
        mw.goto_page(key)


class GuidePage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx

        root = QScrollArea()
        root.setWidgetResizable(True)
        root.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(16)

        layout.addWidget(
            page_title(
                "Hướng dẫn sử dụng",
                "Make_video · Tạo video AI miễn phí, chạy local, không tự gọi dịch vụ trả phí.",
            )
        )

        search = QLineEdit()
        search.setPlaceholderText("Tìm trong hướng dẫn…")
        search.setObjectName("guideSearch")
        layout.addWidget(search)

        intro = _callout(
            "info",
            "Bắt đầu ở đâu?",
            "Make_video tạo video từ prompt, ảnh, video có sẵn. Mọi tác vụ AI chạy qua ComfyUI local (miễn phí). "
            "Nếu chưa có AI engine, bạn vẫn có thể import media và ghép video bằng FFmpeg.",
        )
        layout.addWidget(intro)

        layout.addWidget(_section("1 · Chuẩn bị trước khi tạo"))

        layout.addWidget(
            _step(
                "1",
                "Kiểm tra môi trường",
                "Mở Tổng quan để xác nhận FFmpeg/ffprobe đã cài và xem dung lượng workspace. "
                "Nếu thiếu FFmpeg, cài ffmpeg/ffprobe rồi khởi động lại ứng dụng.",
            )
        )
        layout.addWidget(
            _step(
                "2",
                "Kết nối AI Engine (tùy chọn)",
                "Mở AI Engine, nhập URL ComfyUI (mặc định http://127.0.0.1:8188), bấm Kết nối. "
                "Kết nối thành công chỉ nghĩa ComfyUI phản hồi; vẫn cần nạp workflow/model đã xác minh.",
            )
        )
        layout.addWidget(
            _callout(
                "tip",
                "Mẹo",
                "Không có GPU hay ComfyUI? Dùng chế độ Ảnh → Video (Ken Burns local, FFmpeg) "
                "hoặc import video rồi ghép trong Ghép video. Cả hai đều không cần AI engine.",
            )
        )

        layout.addWidget(_section("2 · Tạo video / Tạo ảnh"))

        layout.addWidget(
            _step(
                "1",
                "Chọn chế độ tạo",
                "Vào Tạo nhanh. Chọn chế độ: Văn bản → Video (T2V), Ảnh → Video (I2V), "
                "Tự tạo ảnh → Video (AUTO I2V), Video → Video (V2V), Chuyển động tham chiếu, "
                "Ảnh tham chiếu → Video, Khung đầu → Khung cuối, Nối dài video, Văn bản → Ảnh (T2I).",
            )
        )
        layout.addWidget(
            _step(
                "2",
                "Nhập nội dung",
                "Nhập prompt mô tả video/ảnh muốn tạo. Có thể thêm negative prompt và motion prompt "
                "nếu engine hỗ trợ. Prompt tiếng Việt được giữ nguyên.",
            )
        )
        layout.addWidget(
            _step(
                "3",
                "Thêm tệp tham chiếu (tùy chọn)",
                "AUTO I2V và T2V không cần ảnh. I2V cần ảnh đầu vào. Ảnh nhân vật và bối cảnh là tùy chọn; "
                "workflow phải hỗ trợ binding đã chọn, nếu không ứng dụng sẽ báo lỗi rõ ràng.",
            )
        )
        layout.addWidget(
            _step(
                "4",
                "Định dạng và biến thể",
                "Chọn khung hình (9:16 / 16:9 / 1:1), thời lượng (giây), seed (để trống = ngẫu nhiên, được lưu), "
                "số biến thể (1–30). Chọn engine tạo ảnh (khi AUTO I2V) và engine video.",
            )
        )
        layout.addWidget(
            _step(
                "5",
                "Tạo và theo dõi",
                "Bấm Tạo video/Tạo ảnh. Tác vụ vào Hàng đợi. Nếu nút bị tắt, đọc lý do dưới màn hình "
                "(thiếu workflow/profile). Xem tiến độ trong Hàng đợi.",
            )
        )
        layout.addWidget(
            _quick_row(
                ctx,
                [
                    ("Mở Tạo nhanh", "Vào màn tạo video", "create"),
                    ("Mở AI Engine", "Kết nối ComfyUI", "providers"),
                    ("Mở Hàng đợi", "Xem tiến độ tác vụ", "queue"),
                ],
            )
        )

        layout.addWidget(_section("3 · Thư viện & Ghép video (không cần AI)"))

        layout.addWidget(
            _step(
                "1",
                "Import media",
                "Vào Thư viện, import ảnh/video/audio. Tệp được kiểm tra thực tế (Pillow/ffprobe), "
                "tính hash và lưu bản sao trong workspace.",
            )
        )
        layout.addWidget(
            _step(
                "2",
                "Ghép video",
                "Chọn video trong Thư viện → Thêm vào Ghép video. Sắp xếp thứ tự, cắt đầu/cuối (trim), "
                "chọn nhạc/giọng đã duyệt (nếu có), đặt kích thước/FPS.",
            )
        )
        layout.addWidget(
            _step(
                "3",
                "Xuất MP4",
                "Bấm Ghép và xuất MP4. FFmpeg render thật, ứng dụng hiển thị đường dẫn output và manifest. "
                "Video ghép/import không được gắn nhãn là video AI.",
            )
        )
        layout.addWidget(
            _quick_row(
                ctx,
                [
                    ("Mở Thư viện", "Import ảnh/video/audio", "library"),
                    ("Mở Ghép video", "Sắp xếp và xuất MP4", "compose"),
                ],
            )
        )

        layout.addWidget(_section("4 · Dự án nhiều cảnh"))

        layout.addWidget(
            _step(
                "1",
                "Tạo dự án",
                "Vào Dự án → Tạo dự án, nhập tên và prompt cảnh đầu tiên. Ứng dụng lưu draft AUTO I2V. "
                "Cần cấu hình profile T2I và workflow video trong AI Engine để chạy.",
            )
        )
        layout.addWidget(
            _step(
                "2",
                "Hoặc import JSON",
                "Chuẩn bị file project JSON theo mẫu trong examples/ và thư mục media tương đối. "
                "Chọn Import JSON rồi chọn thư mục media.",
            )
        )
        layout.addWidget(
            _step(
                "3",
                "Chỉnh sửa và chạy",
                "Chọn cảnh để sửa prompt (tạo revision). Task cũ của cảnh bị hủy, task của cảnh khác được giữ. "
                "Bấm Chạy toàn bộ để tạo/ghép/xuất theo pipeline DAG.",
            )
        )
        layout.addWidget(
            _callout(
                "info",
                "Kết quả xuất",
                "File nằm trong workspace/exports/<project_id>/<timestamp>/: final.mp4, manifest.json, "
                "qa_report.json, credits.txt, kèm no_music.mp4/subtitles.srt khi có.",
            )
        )

        layout.addWidget(_section("5 · Giọng đọc & Bản quyền âm thanh"))

        layout.addWidget(
            _step(
                "1",
                "Cài engine giọng đọc",
                "Cài Voicebox (miễn phí, local) hoặc cấu hình VieNeu runtime (VIENEU_COMMAND). "
                "Trong Cài đặt / Giọng đọc, kiểm tra URL rồi bấm Làm mới.",
            )
        )
        layout.addWidget(
            _step(
                "2",
                "Tạo / clone giọng",
                "Import mẫu WAV/MP3 sạch (3–8 giây, không nhạc/tạp âm), nhập chủ giọng và mục đích, "
                "tick xác nhận quyền → Tạo consent → Tạo profile clone → Nghe thử → Duyệt trước khi dùng.",
            )
        )
        layout.addWidget(
            _callout(
                "warn",
                "Quan trọng về bản quyền giọng",
                "Không clone giọng người khác khi chưa có sự đồng ý rõ ràng. Không dùng để mạo identities. "
                "Chỉ track âm thanh đã APPROVED mới được trộn vào video. Mặc định video không có nhạc.",
            )
        )
        layout.addWidget(
            _quick_row(
                ctx,
                [
                    ("Mở Giọng đọc", "Quản lý giọng và consent", "voice"),
                    ("Mở Âm thanh", "Quản lý nhạc/SFX", "audio"),
                ],
            )
        )

        layout.addWidget(_section("6 · Google Flow (thủ công)"))

        layout.addWidget(
            _step(
                "1",
                "Tạo gói handoff",
                "Trong Hàng đợi, chọn task Flow → Mở gói Flow (copy prompt, mở thư mục media).",
            )
        )
        layout.addWidget(
            _step(
                "2",
                "Tạo clip trên Flow",
                "Mở Google Flow, tự thao tác tạo clip, tải về máy. Ứng dụng không tự upload, không đọc cookie.",
            )
        )
        layout.addWidget(
            _step(
                "3",
                "Import kết quả",
                "Bấm Import kết quả Flow. Ứng dụng ffprobe/hash, ghi provenance external_manual, "
                "không giả mạo API response.",
            )
        )

        layout.addWidget(_section("7 · Hàng đợi & Xử lý sự cố"))

        layout.addWidget(
            _step(
                "1",
                "Theo dõi tác vụ",
                "Hàng đợi hiển thị trạng thái thật (đang chờ, đang tạo, hoàn thành, thất bại…). "
                "Tiến độ % chỉ hiện khi engine đo được, nếu không hiển thị “–”.",
            )
        )
        layout.addWidget(
            _step(
                "2",
                "Hủy và chạy lại",
                "Có thể hủy tác vụ/batch, chạy lại tác vụ lỗi. Sau crash, tác vụ mồ côi cần đối soát (RECONCILE_REQUIRED), không tự gửi lại.",
            )
        )
        layout.addWidget(
            _callout(
                "warn",
                "Nếu gặp lỗi",
                "Đọc mã lỗi và gợi ý trên màn hình. Log chi tiết (đã ẩn dữ liệu nhạy cảm) ở "
                "workspace/logs/studio.log. Khi báo lỗi, đính kèm thông tin môi trường và log.",
            )
        )
        layout.addWidget(
            _callout(
                "info",
                "Tài liệu thêm",
                "Xem docs/USER_GUIDE.md và IMPLEMENTATION_STATUS.md trong kho mã nguồn. "
                "Phím tắt: F1 mở hướng dẫn này, Ctrl+K tìm nhanh màn hình.",
            )
        )

        layout.addStretch(1)
        root.setWidget(container)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(root)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        scroll = self.findChild(QScrollArea)
        if scroll is not None:
            scroll.verticalScrollBar().setValue(0)
