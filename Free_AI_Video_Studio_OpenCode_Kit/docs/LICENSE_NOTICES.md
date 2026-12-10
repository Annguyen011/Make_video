# License notices

Tài liệu này phân biệt **license của code app**, **license dependency**, **license model weights** và
**quyền sử dụng output**. Không có weights/model/FFmpeg/ComfyUI nào được đóng gói trong repo này.

## Dependencies chính (không bundle model)

| Thành phần | License | Ghi chú |
|---|---|---|
| PySide6 / Qt for Python | LGPLv3 (hoặc thương mại từ Qt) | Khi phân phối cần tuân thủ LGPL (dynamic linking, thông báo, không static đóng kín). Kiểm tra lại trước khi build installer. |
| SQLAlchemy | MIT | |
| Alembic | MIT | |
| Pydantic | MIT | |
| HTTPX | BSD-3-Clause | |
| Pillow | HPND (Pillow license) | |
| keyring | MIT | Dùng keyring OS cho secret, không lưu DB. |
| pytest / pytest-qt / ruff | MIT | Chỉ dev. |
| FFmpeg/ffprobe | LGPL 2.1+ hoặc GPL tùy build | App gọi executable bên ngoài, không nhúng. Người dùng cài bản phù hợp; một số build có libx264 (GPL). |
| ComfyUI | GPL-3.0 (repo chính thức) | Chạy như service riêng, không nhúng vào app. |
| VieNeu-TTS | Theo repo chính thức (v3 Turbo) | v4 proprietary API không dùng mặc định. Preset giọng có điều khoản riêng. |

## Model weights (không kèm trong repo)

Mỗi model có license riêng và có thể khác license code:

- Wan2.2 (Alibaba): code repo Apache-2.0, nhưng **kiểm tra license cụ thể của weights/checkpoint** trước khi dùng thương mại.
- FLUX.1 schnell: Apache-2.0 theo repo; FLUX.1 dev khác điều khoản (non-commercial) — không nhầm.
- SDXL: kiểm tra license base/refiner/LoRA từng phần.
- LTX-Video: điều khoản thay đổi theo phiên bản.
- VieNeu-TTS: license model + voice preset riêng; không mặc định mọi preset có quyền thương mại.

App chặn xuất bản production nếu profile có `license_status=unknown/restricted`.

## Âm thanh

- Nhạc/SFX do người dùng import phải có quyền; chỉ track `APPROVED` mới được mix.
- YouTube Audio Library có điều kiện attribution/monetization riêng; app chỉ mở link chính thức, không scrape.
- Không tách nhạc khỏi video nguồn, không né Content ID, không xóa watermark.

## Output do AI tạo

Quyền sử dụng output phụ thuộc cả model license lẫn điều khoản dịch vụ (nếu có). App ghi provenance và
nhắc khai báo nội dung AI khi đăng tải, nhưng không bảo đảm monetization hay không bị bản quyền claim.
Người dùng chịu trách nhiệm kiểm tra quyền ảnh đầu vào, giọng nói, nhạc và model trước khi xuất bản.
