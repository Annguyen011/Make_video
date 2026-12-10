# Make_video

Ứng dụng desktop tạo và hoàn thiện video, giao diện tiếng Việt, chạy local-first.
Mã nguồn chính nằm trong [`Free_AI_Video_Studio_OpenCode_Kit/`](./Free_AI_Video_Studio_OpenCode_Kit/).

## Chạy trên Linux

Cần Python 3.11–3.14 và FFmpeg/ffprobe. Từ thư mục dự án:

```bash
cd Free_AI_Video_Studio_OpenCode_Kit
./scripts/dev_setup.sh
cd ..
./run.sh
```

Sau khi đã cài môi trường, có thể chạy `./run.sh` trực tiếp từ thư mục gốc.

## Lưu ý về tạo video AI

Để tạo video AI cần kết nối ComfyUI và cấu hình workflow cùng model tương thích.
Máy phát triển hiện tại chưa có engine/model AI được xác minh; ứng dụng không giả
thành công. Nhập media, ghép và xuất video bằng FFmpeg là các luồng riêng.
Xem [hướng dẫn sử dụng](./Free_AI_Video_Studio_OpenCode_Kit/docs/USER_GUIDE.md)
và [trạng thái triển khai](./Free_AI_Video_Studio_OpenCode_Kit/IMPLEMENTATION_STATUS.md).
