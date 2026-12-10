# Hướng dẫn sử dụng – Free AI Video Studio V4

## 1. Khởi động lần đầu

1. Cài Python 3.11/3.12, FFmpeg, rồi `pip install -e .` (hoặc dùng bản build).
2. Chạy `python -m free_video_studio`.
3. Trang **Tổng quan** kiểm tra môi trường, thống kê hàng đợi/thư viện và có nút đi nhanh tới Tạo video.
   - Chưa kết nối ComfyUI hoặc chưa có workflow: app nói rõ trạng thái; bạn vẫn **import và ghép video** được.
   - Muốn có AI thật: mở **AI Models**, chạy ComfyUI riêng, nhập URL, nạp workflow profile đã xác minh.
   - Nếu ComfyUI báo `Torch not compiled with CUDA enabled`, ứng dụng thử lại một lần với `--cpu`;
     ComfyUI có thể khởi động nhưng sinh model trên CPU rất chậm.
4. Dữ liệu nằm trong workspace (mặc định `~/.local/share/free-ai-video-studio`). Có thể đổi bằng
   `FREE_VIDEO_STUDIO_WORKSPACE`.

## 2. Tạo video nhanh

- Mặc định là **Tự tạo ảnh từ prompt → Video (AUTO I2V)**: không cần tải ảnh lên; ảnh khung đầu
  được tạo từ prompt ảnh, hoặc dùng prompt video nếu prompt ảnh để trống.
- Có thể thêm riêng **Ảnh nhân vật** và **Ảnh bối cảnh**; cả hai tùy chọn. Workflow video phải
  hỗ trợ đúng binding tham chiếu đã chọn, nếu không app báo lỗi thay vì lặng lẽ bỏ ảnh.
- Chọn chế độ khác khi cần: T2V (chỉ prompt), I2V (cần ảnh đầu), V2V, motion transfer, reference,
  first-last, extend hoặc T2I.
- Làm theo các mục **1 · Nội dung**, **2 · Ảnh tham chiếu**, **3 · Định dạng video**; mục âm thanh là tùy chọn.
- Nhập prompt (tiếng Việt được giữ nguyên), negative/motion prompt nếu engine hỗ trợ.
- Chọn khung dọc/ngang/vuông và thời lượng theo giây; thumbnail giúp kiểm tra nhanh ảnh nhân vật/bối cảnh.
- Thêm tệp theo role hiện ra; số biến thể 1–30; seed trống = ngẫu nhiên nhưng **được lưu**.
- Với AUTO I2V, chọn profile T2I sẵn sàng; app xếp ảnh → video theo đúng thứ tự phụ thuộc.
- Bấm **Tạo video** → task DAG vào Hàng đợi. Trạng thái và công đoạn được hiển thị bằng tiếng Việt; hàng đợi chỉ tự làm mới khi đang mở.
  Không có workflow video hoặc profile T2I
  phù hợp thì nút bị tắt, trạng thái nêu rõ lý do.

## 3. Thư viện và Ghép video (không cần AI)

1. **Thư viện** → Import ảnh/video/audio. Tệp được kiểm tra thật (Pillow/ffprobe), hash, lưu bản sao trong workspace.
2. Chọn video → **Thêm vào Ghép video**.
3. **Ghép video**: sắp thứ tự, trim từng clip, chọn giọng đọc đã tạo/nhạc đã duyệt, đặt kích thước/FPS.
4. **Ghép và xuất MP4** → FFmpeg render thật; màn hình hiện đường dẫn output + manifest.
5. Video AI và video ghép được ghi provenance khác nhau: không bao giờ gắn nhãn AI cho output FFmpeg/import.

## 4. Dự án nhiều cảnh

- Trong **Dự án**, chọn **Tạo dự án**, nhập tên dự án và prompt cảnh đầu tiên. App lưu một draft
  AUTO I2V; không cần ảnh đầu vào vì chế độ này tạo ảnh từ prompt. Muốn chạy, hãy cấu hình profile
  T2I và workflow video tương thích trong **AI Models**.
- Hoặc chuẩn bị file project JSON theo `examples/project_v3.example.json` và media tương đối trong
  một thư mục; chọn **Import JSON** rồi chọn thư mục media.
- Xem danh sách cảnh; chọn cảnh và sửa prompt (tạo revision). Task cũ của cảnh đó và task phụ thuộc
  bị hủy; task của cảnh khác được giữ; output cũ không bị xóa.
- **Chạy toàn bộ** → DAG: sinh ảnh/video từng cảnh → narration/subtitle (nếu có) → compose → QA → export.
- Kết quả trong `workspace/exports/<project_id>/<timestamp>/`: `final.mp4`, `manifest.json`,
  `qa_report.json`, `credits.txt`, kèm `no_music.mp4`/`subtitles.srt` khi có.

## 5. Hàng loạt

- Chuẩn bị CSV V3 (cột ở đặc tả §9) hoặc legacy, hay JSON.
- **Hàng loạt** → chọn tệp + thư mục media → **Xem trước**: từng dòng hợp lệ/lỗi rõ ràng.
- Chỉ các dòng hợp lệ được chạy sau khi bạn xác nhận. Đường dẫn tuyệt đối, `..`, symlink thoát thư mục bị từ chối.
- Không nhận đường dẫn mẫu giọng trong batch: chỉ voice profile ID đã duyệt.

## 6. Giọng đọc và clone

- Cần runtime VieNeu riêng (`VIENEU_COMMAND`). Không có thì các nút tạo/đọc bị tắt.
- **Giọng đọc** → tạo profile preset hoặc clone:
  1. Import mẫu WAV/MP3 sạch (khuyến nghị 3–8 giây, không nhạc/tạp âm).
  2. Nhập chủ giọng, mục đích, tick xác nhận quyền → Tạo consent.
  3. Tạo profile clone → nghe thử → **Duyệt** trước khi dùng.
  4. **Thu hồi** profile/consent: task clone đang chờ bị hủy, cache bị vô hiệu.
- Không clone giọng người khác khi chưa có sự đồng ý; không dùng để mạo danh.

## 7. Google Flow (thủ công)

- Với cảnh phù hợp, task handoff tạo gói trong `workspace/handoffs/<task_id>/` gồm `prompt.txt`,
  `manifest.json`, `media/` theo thứ tự.
- **Hàng đợi** → chọn task → **Mở gói Flow** (copy prompt, mở thư mục) → **Mở Google Flow** → tự tạo clip.
- Tải clip về, bấm **Import kết quả Flow**. App ffprobe/hash, ghi provenance `external_manual`,
  provider claim do bạn khai báo. Không tự upload/đọc cookie.

## 8. Hàng đợi và phục hồi

- Bảng task hiển thị trạng thái thật; tiến độ % chỉ khi provider đo được, ngược lại là `–`.
- Hủy task/batch, chạy lại task lỗi, **Phục hồi sau crash** (task mồ côi → `RECONCILE_REQUIRED`, không tự gửi lại).
- `WAITING_EXTERNAL` = đang chờ bạn thao tác ngoài (Flow). `WAITING_APPROVAL` = cần bạn duyệt.

## 9. Âm thanh và quyền

- **Âm thanh** → import nhạc/SFX và điền nguồn, license, attribution, trạng thái.
- Chỉ track `APPROVED` mới được trộn vào video; mặc định video **không nhạc**.
- Audio của clip nguồn bị bỏ mặc định. Không tách nhạc khỏi video có sẵn nếu không chứng minh được.

## 10. Mẹo và giới hạn

- Native resolution của model khác kích thước export 1080×1920: manifest ghi cả hai, không gọi upscale là native 1080p.
- Không có GPU: dùng máy ComfyUI khác do bạn quản lý, hoặc Flow thủ công, hoặc import/ghép.
- Nếu lỗi: đọc mã lỗi + gợi ý; log trong `workspace/logs/studio.log` (đã redact, không chứa prompt mặc định).
