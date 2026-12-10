# Cách mở dự án bằng OpenCode
1. Giải nén ZIP vào thư mục mới (nếu đã có code, sao lưu rồi chỉ merge nội dung mới, không ghi đè memory/status đang dùng).
2. Mở đúng thư mục gốc trong OpenCode Desktop, hoặc terminal cd vào thư mục rồi chạy `opencode`.
3. Chọn Build agent và gửi: `RESUME PROJECT. Đọc AGENTS.md, hai đặc tả trong docs và toàn bộ memory, kiểm tra workspace rồi triển khai milestone chưa hoàn thành. Cập nhật checkpoint sau từng phần và ghi kết quả kiểm thử thật.`
4. Trước khi đóng, gửi `CHECKPOINT` và kiểm tra memory đã được cập nhật. Session chat do OpenCode lưu riêng; memory chỉ là bản tóm tắt để dùng xuyên session/model.
5. Khi mở lại, chọn session cũ hoặc tạo session mới và gửi `RESUME PROJECT`.

## Sao lưu session bằng CLI
`opencode session list` để lấy ID. Với CLI theo docs hiện hành:
`opencode session export SES_ID > backups/session.json`
`opencode session import backups/session.json`
Thay SES_ID bằng ID thật. Dùng `opencode session --help` kiểm tra cú pháp phiên bản đang cài. Bản cũ có thể dùng `opencode export SES_ID` và `opencode import ...`. File export có thể có dữ liệu riêng tư; không đưa lên git, không chia sẻ công khai. Dùng tên file khác nhau để tránh ghi đè. Có thể dùng --sanitize nếu phiên bản hỗ trợ và muốn giảm dữ liệu nhạy cảm.

Tài liệu chính thức: https://opencode.ai/docs/instructions/ và https://opencode.ai/docs/cli/commands/.
