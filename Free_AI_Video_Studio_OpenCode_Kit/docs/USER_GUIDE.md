# Hướng dẫn sử dụng – Free AI Video Studio V3

Make_video là ứng dụng desktop tạo và hoàn thiện video, chạy **local-first**, giao diện tiếng Việt, **miễn phí** (không tự gọi dịch vụ trả phí). Mọi tác vụ AI chạy qua ComfyUI do bạn quản lý; nếu chưa có AI engine, bạn vẫn có thể import media và ghép video bằng FFmpeg.

---

## Mục lục

1. [Khởi động lần đầu](#1-kh-á-i-kh-á-i-kh-i-t-í-n-the-o)
2. [Tổng quan màn hình chính](#2-t-ng-quan-m-n-h-nh-ch-nh)
3. [Tạo video / Tạo ảnh nhanh](#3-t-o-video-ta-nh-hanh)
4. [Chế độ tạo video (tùy chọn)](#4-ch-i-ta-o-video-t-y-ch-n)
5. [Thư viện & Ghép video (không cần AI)](#5-th-vi-n-gh-p-video-kh-c-c-n-ai)
6. [Dự án nhiều cảnh](#6-d-anh-nhiu-cnh)
7. [Giọng đọc & Bản quyền âm thanh](#7-gi-ng-nh-v-bn-quyn-am-thanh)
8. [Google Flow (thủ công)](#8-google-flow-th-c-cng)
9. [Hàng đợi & Xử lý sự cố](#9-h-n-g-i-x-l-s-c)
10. [Mẹo & Giới hạn](#10-m-eto-gi-i-hn)

---

<a id="1-kh-á-i-kh-á-i-kh-i-t-í-n-the-o"></a>
## 1. Khởi động lần đầu

### Yêu cầu hệ thống
- Python 3.11–3.14
- FFmpeg và ffprobe (để kiểm tra, xử lý video local)
- ComfyUI (tùy chọn, chỉ cần nếu muốn tạo video AI thật)

### Cách chạy
```bash
cd Free_AI_Video_Studio_OpenCode_Kit
./scripts/dev_setup.sh   # tạo môi trường Python (chỉ lần đầu)
cd ..
./run.sh                 # khởi động ứng dụng
```

Sau khi đã cài, có thể chạy trực tiếp `./run.sh` từ thư mục gốc.

### Workspace
Dữ liệu (asset, dự án, file xuất, log) lưu trong workspace mặc định `~/.local/share/free-ai-video-studio`. Có thể thay đổi bằng biến môi trường `FREE_VIDEO_STUDIO_WORKSPACE`.

> 💡 **Lưu ý:** Ứng dụng không giả tạo kết quả AI. Để tạo video AI thật, cần kết nối ComfyUI và nạp workflow/model đã xác minh. Máy chưa có engine/model AI được xác minh thì các luồng tạo AI bị tắt, nhưng import/ghép video vẫn dùng được.

---

<a id="2-t-ng-quan-m-n-h-nh-ch-nh"></a>
## 2. Tổng quan màn hình chính

Thanh điều hướng bên trái chia thành 3 nhóm:

| Nhóm | Màn hình | Chức năng |
|------|----------|-----------|
| **SÁNG TẠO** | Tổng quan | Kiểm tra môi trường, thống kê, vào tạo nhanh |
| | Tạo nhanh | Tạo video/ảnh từ prompt |
| | Tạo ảnh | Tạo ảnh từ prompt (T2I) |
| | Chuyển động | Chuyển động tham chiếu (motion transfer) |
| | Giọng đọc | Quản lý giọng và consent |
| | Hàng loạt | Chạy nhiều tác vụ từ CSV/JSON |
| **KHÔNG GIAN LÀM VIỆC** | Dự án | Quản lý dự án nhiều cảnh |
| | Ghép video | Sắp xếp, trim, xuất MP4 |
| | Thư viện | Import ảnh/video/audio |
| | Hàng đợi | Theo dõi tiến độ tác vụ |
| **HỆ THỐNG** | AI Engine | Kết nối ComfyUI, nạp workflow |
| | Âm thanh | Quản lý nhạc/SFX và bản quyền |
| | Hướng dẫn | Xem hướng dẫn này (phím F1) |
| | Cài đặt | Giao diện, theme, đường dẫn |

Topbar có nút **Tìm nhanh (Ctrl+K)**, **Hướng dẫn (F1)**, và **Tạo video** để vào màn tạo nhanh.

---

<a id="3-t-o-video-ta-nh-hanh"></a>
## 3. Tạo video / Tạo ảnh nhanh

Vào màn **Tạo nhanh**, đi theo các bước từ trên xuống:

### Bước 1: Chọn chế độ tạo
Chọn kiểu tạo phù hợp (xem mục 4 chi tiết). Mặc định là **AUTO I2V** (tự tạo ảnh từ prompt rồi sinh video).

### Bước 2: Nhập nội dung
- **Prompt \*:** Mô tả video/ảnh muốn tạo. Tiếng Việt được giữ nguyên.
- **Negative (tùy chọn):** Nội dung không muốn xuất hiện (nếu engine hỗ trợ).
- **Motion prompt (tùy chọn):** Mô tả chuyển động, camera, nhịp điệu.

### Bước 3: Thêm tệp tham chiếu (tùy chọn)
AUTO I2V và T2V **không cần ảnh**. I2V **cần ảnh đầu vào**. Ảnh nhân vật và bối cảnh là tùy chọn; workflow phải hỗ trợ binding đã chọn, nếu không ứng dụng báo lỗi rõ ràng.

### Bước 4: Định dạng và biến thể
| Trường | Ý nghĩa |
|--------|---------|
| Khung hình | 9:16 (dọc), 16:9 (ngang), 1:1 (vuông) |
| Thời lượng | Số giây (0.5–120) |
| Seed | Để trống = ngẫu nhiên, nhưng được lưu |
| Số biến thể | 1–30 |
| Engine | Tự động chọn hoặc chọn engine cụ thể |

### Bước 5: Tạo và theo dõi
Bấm **Tạo video** / **Tạo ảnh**. Tác vụ vào **Hàng đợi**. Nếu nút bị tắt, đọc lý do hiển thị dưới màn hình (thiếu workflow/profile). Xem tiến độ trong Hàng đợi.

> ⚠️ Nút **Tạo video** bị tắt nếu chưa có engine đã xác minh cho chế độ đã chọn. Mở **AI Engine** để kết nối ComfyUI và nạp workflow.

---

<a id="4-ch-i-ta-o-video-t-y-ch-n"></a>
## 4. Chế độ tạo video (tùy chọn)

| Chế độ | Input bắt buộc | Input tùy chọn | Mô tả |
|--------|---------------|----------------|-------|
| T2V | Prompt | Negative, seed, aspect | Tạo video trực tiếp từ văn bản |
| I2V | Prompt, ảnh đầu | Ảnh cuối nếu hỗ trợ | Ảnh đầu làm khung mở đầu |
| AUTO I2V | Prompt | Ảnh nhân vật, bối cảnh | Tự tạo ảnh khung đầu rồi sinh video |
| V2V | Prompt, video nguồn | Strength, mask | Biến đổi nội dung video đầu vào |
| Motion transfer | Prompt, ảnh chủ thể, video chuyển động | Loại điều khiển, strength | Lấy chuyển động từ video tham chiếu |
| Reference to video | Prompt, ảnh tham chiếu | Ảnh đầu/cuối nếu profile hỗ trợ | Tạo video từ ảnh tham chiếu |
| First-last | Prompt, ảnh đầu, ảnh cuối | Negative | Từ khung đầu đến khung cuối |
| Extend | Prompt, video nguồn | Thời gian bổ sung | Nối dài video (không loop) |
| T2I | Prompt | Negative, seed, aspect | Chỉ tạo ảnh, không tạo video |

> 🔍 Không có profile đã kiểm minh cho chế độ thì nút bị tắt hoặc chuyển qua manual handoff, không coi là hoàn thành.

---

<a id="5-th-vi-n-gh-p-video-kh-c-c-n-ai"></a>
## 5. Thư viện & Ghép video (không cần AI)

### Thư viện
1. Vào **Thư viện** → Import ảnh/video/audio.
2. Tệp được kiểm tra thật (Pillow/ffprobe), tính hash, lưu bản sao trong workspace.

### Ghép video
1. Chọn video trong Thư viện → **Thêm vào Ghép video**.
2. Sắp xếp thứ tự, cắt đầu/cuối (trim) từng clip.
3. Chọn nhạc/giọng đã duyệt (nếu có), đặt kích thước/FPS.
4. Bấm **Ghép và xuất MP4** → FFmpeg render thật, hiển thị đường dẫn output và manifest.

> ℹ️ Video ghép/import **không được gắn nhãn là video AI**. Provenance ghi rõ là FFmpeg/import.

---

<a id="6-d-anh-nhiu-cnh"></a>
## 6. Dự án nhiều cảnh

1. Vào **Dự án** → **Tạo dự án**, nhập tên và prompt cảnh đầu tiên. Ứng dụng lưu draft AUTO I2V.
2. Hoặc chuẩn bị file project JSON theo mẫu trong `examples/` và thư mục media tương đối → **Import JSON** → chọn thư mục media.
3. Chọn cảnh để sửa prompt (tạo revision). Task cũ của cảnh bị hủy, task của cảnh khác được giữ, output cũ không bị xóa.
4. Bấm **Chạy toàn bộ** → DAG: sinh ảnh/video từng cảnh → narration/subtitle → compose → QA → export.
5. Kết quả trong `workspace/exports/<project_id>/<timestamp>/`: `final.mp4`, `manifest.json`, `qa_report.json`, `credits.txt`, kèm `no_music.mp4`/`subtitles.srt` khi có.

---

<a id="7-gi-ng-nh-v-bn-quyn-am-thanh"></a>
## 7. Giọng đọc & Bản quyền âm thanh

### Giọng đọc
Có thể dùng Voicebox local (nút **Cài Voicebox** để tải source và cài gói theo yêu cầu) hoặc VieNeu runtime qua
`VIENEU_COMMAND`. Voicebox chỉ được cài khi bạn chủ động bấm nút cài; bấm Khởi động/Đọc thử không
tự tải bộ cài. Server Voicebox do app khởi động sẽ được dừng khi đóng app; server chạy bên ngoài
không bị app dừng.

1. Import mẫu WAV/MP3 sạch (khuyến nghị 3–8 giây, không nhạc/tạp âm).
2. Nhập chủ giọng, mục đích, tick xác nhận quyền → Tạo consent.
3. Tạo profile clone → **Duyệt** thủ công trước khi đọc thử hoặc dùng trong tác vụ.
4. Thu hồi profile/consent: task clone đang chờ bị hủy, cache bị vô hiệu.

### Âm thanh & Bản quyền
- Import nhạc/SFX kèm nguồn, license, attribution, trạng thái.
- Chỉ track **APPROVED** mới được trộn vào video; mặc định video **không nhạc**.
- Audio của clip nguồn bị bỏ mặc định. Không tách nhạc từ video có sẵn nếu chưa chứng minh được quyền.

> ⛔ **Quan trọng:** Không clone giọng người khác khi chưa có sự đồng ý rõ ràng. Không dùng để mạo identities. Không auto publish.

---

<a id="8-google-flow-th-c-cng"></a>
## 8. Google Flow (thủ công)

Google Flow là luồng **thủ công** trên trình duyệt, ứng dụng không tự upload/đọc cookie.

1. Trong **Hàng đợi**, chọn task Flow → **Mở gói Flow** (copy prompt, mở thư mục media).
2. Mở Google Flow, tự tạo clip, tải về máy.
3. Bấm **Import kết quả Flow**. Ứng dụng ffprobe/hash, ghi provenance `external_manual`, provider claim do bạn khai báo. Không tự upload/đọc cookie.
4. Nếu clip có native audio, mặc định bỏ; giữ khi bạn review quyền và xác nhận.

---

<a id="9-h-n-g-i-x-l-s-c"></a>
## 9. Hàng đợi & Xử lý sự cố

- Bảng task hiển thị trạng thái thật (đang chờ, đang tạo, hoàn thành, thất bại…).
- Tiến độ % chỉ hiện khi engine đo được; nếu không có hiển thị `–`.
- Có thể hủy tác vụ/batch, chạy lại tác vụ lỗi.
- Sau crash, tác vụ mồ côi → `RECONCILE_REQUIRED`, không tự gửi lại.
- `WAITING_EXTERNAL` = chờ bạn thao tác ngoài (Flow). `WAITING_APPROVAL` = cần bạn duyệt.
- Nếu lỗi: đọc mã lỗi + gợi ý; log chi tiết (đã ẩn dữ liệu nhạy cảm) ở `workspace/logs/studio.log`.

---

<a id="10-m-eto-gi-i-hn"></a>
## 10. Mẹo & Giới hạn

| Mẹo | Chi tiết |
|-----|----------|
| Không GPU | Dùng máy ComfyUI khác do bạn quản lý, hoặc Flow thủ công, hoặc import/ghép video |
| Độ phân giải | Native resolution của model khác kích thước export; manifest ghi cả hai, không gọi upscale là native 1080p |
| Phím tắt | F1 mở hướng dẫn, Ctrl+K tìm nhanh màn hình |
| Xem thêm | `docs/USER_GUIDE.md`, `IMPLEMENTATION_STATUS.md` trong kho mã nguồn |
| Báo lỗi | Đính kèm thông tin môi trường và log đã ẩn dữ liệu nhạy cảm |

---

## Bắt đầu nhanh (tóm tắt)

1. Chạy `./run.sh`.
2. Mở **Tổng quan** → kiểm tra FFmpeg và ComfyUI.
3. Muốn tạo AI: vào **AI Engine** → kết nối ComfyUI → nạp workflow/model.
4. Vào **Tạo nhanh** → chọn chế độ → nhập prompt → bấm **Tạo video**.
5. Xem tiến độ trong **Hàng đợi**.
6. Muốn ghép video không AI: **Thư viện** import → **Ghép video** → xuất MP4.

> Cần trợ giúp thêm? Nhấn **F1** trong ứng dụng hoặc xem `docs/USER_GUIDE.md`.
