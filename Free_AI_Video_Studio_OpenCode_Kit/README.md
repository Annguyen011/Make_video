# Make_video — Free AI Video Studio V3

Ứng dụng desktop Python/PySide6 với giao diện tiếng Việt để tạo và hoàn thiện video theo hướng
**local-first, FREE_ONLY**. Hỗ trợ prompt, ảnh tham chiếu tùy chọn, workflow ComfyUI, thư viện media,
hàng đợi tác vụ, lồng tiếng/phụ đề, ghép clip và xuất MP4.

> Tình trạng trung thực: video AI cần ComfyUI cùng workflow/model được cấu hình và xác minh.
> Môi trường phát triển hiện tại chưa có ComfyUI/GPU/model, vì vậy chưa xác nhận sinh video AI thật.
> Không có AI engine, ứng dụng không giả kết quả; chức năng nhập media và dựng video bằng FFmpeg
> vẫn dùng được.

## Đã triển khai trong repo

- **Nền tảng**: SQLite + SQLAlchemy + Alembic migrations, workspace an toàn, typed error, logging có redaction, cấu hình FREE_ONLY cố định.
- **Media thật**: ffprobe/FFmpeg cho normalize, trim, concat, mux giọng đọc, trộn nhạc có quyền, xuất MP4 H.264/AAC, QA decode.
- **DAG bền vững**: task/attempt/output/dependency trong SQLite, claim CAS chống chạy trùng, retry/cancel/recover, WAITING_EXTERNAL, RECONCILE_REQUIRED.
- **Contracts V3**: ProjectInput/SceneInput/SpeechRequest/TaskSpec/ProviderCapabilities/AssetManifest (Pydantic strict).
- **Providers**: ComfyUI HTTP adapter thật (system_stats, upload, prompt, history, queue, view) + workflow profile registry có hash/allowlist/license; VieNeu-TTS adapter qua subprocess JSONL; Google Flow manual handoff; official Google API bị loại khỏi FREE_ONLY.
- **Ứng dụng**: project/scene revision + invalidation chọn lọc, batch CSV/JSON, voice consent + clone profile, thư viện asset, ghép video, hàng đợi, handoff package, export bundle.
- **Giao diện**: shell điều hướng có nhóm/thu gọn, tìm nhanh `Ctrl+K`, theme tối/sáng/theo hệ thống, hướng dẫn theo trạng thái, form tạo theo bước và 13 khu vực chức năng.

## Yêu cầu

- Python **3.11–3.14** (đã kiểm tra trên Python 3.12).
- **FFmpeg + ffprobe** trong PATH.
- Tùy chọn để tạo AI thật: **ComfyUI** chạy riêng (môi trường Python/GPU riêng) + model đã tải theo license của bạn.
- Tùy chọn giọng đọc: runtime **VieNeu-TTS** riêng (xem `docs/PROVIDERS.md`).
- Không cần API trả phí, không cần tài khoản online để import/ghép video.

## Cài đặt và chạy trên Linux

```bash
./scripts/dev_setup.sh
./scripts/run.sh
```

Có thể chạy bằng Python trực tiếp sau khi cài dependencies:

```bash
python -m pip install -e ".[dev]"
python -m free_video_studio
```

Cấu hình qua biến môi trường (xem `.env.example`) hoặc trang Cài đặt. Dữ liệu workspace mặc định ở
`~/.local/share/free-ai-video-studio/` (Linux), tách khỏi mã nguồn.

## Kiểm thử

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/unit -q
```

Kết quả kiểm thử và các giới hạn được ghi trong `IMPLEMENTATION_STATUS.md`. Test AI thật cần
engine/GPU riêng; nếu chưa có engine, không đánh dấu là đã xác minh.

Tài liệu UI: `docs/UI_DESIGN_SYSTEM_V4.md` và `docs/UX_GUIDELINES_V4.md`. Các hướng dẫn ghi rõ
phần đã triển khai và phần redesign còn lại.

## Chính sách FREE_ONLY

Không gọi API phát sinh phí, không trial tự chuyển paid, không thẻ, không lách quota, không dùng
cookie/private API của Google Flow. Flow chỉ là handoff thủ công: app chuẩn bị prompt + media,
người dùng tự tạo clip trong Flow rồi import kết quả về. Không tự tải model lớn, không tự cài driver,
không upload dữ liệu ra ngoài khi chưa có đồng ý. Clone giọng cần consent rõ ràng và có thể thu hồi.

## Giới hạn đã biết

- Máy phát triển hiện tại chưa có ComfyUI/workflow/model → chưa xác minh được sinh video AI thật (T45/V301/V302/V340 ở trạng thái `BLOCKED_REAL_ENGINE`). Adapter ComfyUI được kiểm tra với mock HTTP server.
- Không kèm model weights, FFmpeg hay ComfyUI trong repo/bản cài.
- Đóng gói PyInstaller chưa được xác minh trên máy này (V335 `NOT_TESTED`).
- Một số đường nâng cao (resume sau crash, partial export, VACE/Extend thật) phụ thuộc engine thật và được ghi rõ là chưa nghiệm thu trong status.

## Cấu trúc

```text
src/free_video_studio/
  domain/          # enums, errors, policies, contracts
  application/     # services, DAG, queue, worker, project, batch, assembly, export, voice, handoff
  infrastructure/  # db, providers, media, storage, hardware, logging
  ui/              # PySide6 pages
migrations/        # Alembic
tests/unit/        # unit tests offline + mock HTTP + FFmpeg thật
workflows/         # chỉ workflow API thật đã xác minh (hiện chưa có)
scripts/           # dev_setup, run, build, check_environment, vieneu_worker
docs/              # đặc tả, provider notes, user guide, license notices
```

`memory/` và tệp cấu hình/hướng dẫn agent nội bộ không nằm trong bản công khai.
