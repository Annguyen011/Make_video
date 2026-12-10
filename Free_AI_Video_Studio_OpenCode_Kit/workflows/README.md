# Workflows (ComfyUI API-format graphs)

Thư mục này chỉ chứa workflow **thật đã xác minh**. Mỗi profile là một thư mục con:

```text
workflows/<profile_id>/
  profile.json      # metadata + bindings + license + native presets
  workflow_api.json # graph export API-format từ ComfyUI đã chạy thật
  README.md         # model files, revision, license, cách test
```

Quy tắc:

- Không tạo graph giả hoặc node ID giả. Nếu chưa có ComfyUI, không có profile nào ở đây.
- `profile.json` phải khai báo `graph_sha256` khớp file graph, `required_node_classes`
  đầy đủ (allowlist), `output_node_ids`, `license_status` và `model_revision`.
- Chỉ node local. Node API/partner/cloud bị chặn bởi FREE_ONLY.
- `profile.template.json` trong `examples/` là template tắt, không chạy được.
- Model weights không nằm trong repo; tải theo hướng dẫn chính thức sau khi người dùng đồng ý.

Khi có ComfyUI thật: mở official workflow Wan2.2, chạy thử, export API format, điền binding
chính xác rồi bật profile. Chưa xác minh runtime thì Generate bị tắt với lý do cụ thể.
