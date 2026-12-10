# Providers

Kiểm tra lại: **2026-12-10**. Không có tuyên bố nào từng provider được coi là đã chạy thật nếu chưa có bằng chứng.
Mọi model/API/quota đều có thể thay đổi; đọc tài liệu chính thức trước khi bật.

## Trạng thái trên máy phát triển hiện tại

| Provider/profile | Vai trò | Trạng thái thực tế |
|---|---|---|
| ComfyUI HTTP adapter | image/video local | Code + mock HTTP tests PASS. ComfyUI cài local nhưng lần khởi chạy quan sát được thất bại do PyTorch CPU-only; chưa xác nhận server/generation thật. |
| Workflow profiles | graph đã xác minh | **Chưa có profile nào**. `workflows/` chỉ có README hướng dẫn. Không tạo graph giả. |
| Wan2.2 TI2V 5B / I2V 14B / VACE / LTX | video AI | Chưa tải weights, chưa có GPU NVIDIA trên máy này → BLOCKED_REAL_ENGINE. |
| VieNeu-TTS local | giọng Việt/clone | Adapter + protocol có test với worker giả. SDK/model chưa cài → chưa có giọng thật. |
| Google Flow | handoff thủ công | Package + import đã hoạt động (test). Không automation, không cookie/API riêng. |
| Gemini/Vertex/Veo official API | cloud | **Không triển khai**, disabled dưới FREE_ONLY vì chưa chứng minh hard free cap. Không có nhánh code gọi mạng. |
| Manual import | ảnh/video/audio | Hoạt động thật (FFmpeg/Pillow). |
| test.fake | test only | Chỉ trong `tests/fixtures`, không xuất hiện ở UI production. |

Quan sát phần cứng: Linux, không phát hiện GPU qua `nvidia-smi`, ~15 GiB RAM, Python 3.11.16, FFmpeg 8.1.2. ComfyUI venv hiện có `torch 2.15.0+cpu` (`torch.version.cuda=None`; `torch.cuda.is_available()=False`).

Khi log có `Torch not compiled with CUDA enabled`, ComfyUI đang chọn CUDA dù PyTorch chỉ có CPU. Trang AI Models thử lại đúng một lần với `--cpu`; ComfyUI hỗ trợ cờ này, nhưng sinh model trên CPU có thể rất chậm. Việc server khởi động không chứng minh đã có workflow/model tương thích.

Khi đóng ứng dụng, process ComfyUI do ứng dụng khởi chạy sẽ được terminate rồi kill nếu cần. Một ComfyUI người dùng tự chạy bên ngoài ứng dụng sẽ không bị đóng.

## ComfyUI (local hoặc máy do người dùng quản lý)

Nguồn chính thức: <https://docs.comfy.org/development/comfyui-server/comms_routes> và
<https://docs.comfy.org/tutorials/video/wan/wan2_2>.

Các route được implement (`infrastructure/providers/comfyui.py`), đã test với mock server đúng shape:

| Route | Dùng cho |
|---|---|
| `GET /system_stats` | health, GPU/VRAM thật nếu server trả |
| `GET /object_info[/<class>]` | kiểm tra node class sẵn có |
| `POST /upload/image` (multipart, `type=input`, `overwrite=false`) | ảnh đầu vào, tên theo SHA256 |
| `POST /prompt` `{prompt, client_id}` | submit; lưu `prompt_id` ngay |
| `GET /history/{prompt_id}` | trạng thái + outputs thật |
| `GET /queue` | pending/running, cancel scoped |
| `GET /view?filename&subfolder&type` | tải output có giới hạn byte |
| `POST /queue` `{"delete": [...]}` | chỉ hủy prompt đang pending |
| `POST /interrupt` | **không dùng** cho engine chia sẻ; chỉ khi engine thuộc app và đã xác minh |

Quy tắc an toàn: không cookie, không reverse-engineer, không chạy lệnh tùy ý trên server, không ghi đè output của engine ngoài workspace,
không coi HTTP 200 là thành công cuối (phải có history + media hợp lệ), timeout sau POST → `RECONCILE_REQUIRED`, không gửi lại mù.

### Workflow profile

Template tắt: `examples/profile.template.json`. Profile production phải có:

- `graph_sha256` khớp `workflow_api.json` (API format, export từ ComfyUI đã chạy).
- `required_node_classes` là allowlist đầy đủ; node API/partner/cloud bị chặn.
- Binding đúng `{node_id, input_name, value_type}` tới input widget thật.
- `output_node_ids`, `native_presets`, `model_revision`, `license_reference`, `license_status=verified_for_intended_use`.
- Không placeholder, không node ID đoán.

Model Wan2.2 5B theo tài liệu ComfyUI (cần xác minh lại revision/size/hash khi tải):
`wan2.2_ti2v_5B_fp16.safetensors` (diffusion_models), `umt5_xxl_fp8_e4m3fn_scaled.safetensors`
(text_encoders), `wan2.2_vae.safetensors` (vae). Không tự tải; cần người dùng đồng ý.

## VieNeu-TTS (giọng Việt local)

Nguồn: <https://github.com/pnnbao97/VieNeu-TTS> (v3 Turbo open source; v4 là API proprietary, **không** dùng làm local mặc định).

- App không import SDK vào GUI process. Adapter chạy lệnh runtime riêng (`VIENEU_COMMAND`), giao tiếp JSONL
  (`scripts/vieneu_worker.py`): `health`, `list_voices`, `synthesize`.
- Method tổng hợp phụ thuộc phiên bản SDK nên phải cấu hình `VIENEU_SYNTH_METHOD` sau khi đọc docs SDK đã cài;
  không đoán method.
- Chưa cài SDK/model trên máy này → không có WAV giọng thật. Automated test không chứng minh chất lượng giọng người; cần nghe thủ công.
- Clone: chỉ với consent được xác nhận (`voice_consents`), mẫu 1–60 giây (khuyến nghị 3–8), duyệt profile trước khi dùng, thu hồi được.
  Không danh sách giọng người nổi tiếng, không suy đoán danh tính.

## Google Flow (handoff thủ công)

- Trang chính thức: <https://labs.google/fx/tools/flow>; credit: <https://support.google.com/flow/answer/16526234>.
- App chỉ đóng gói prompt + media + hướng dẫn, mở URL, chờ người dùng (`WAITING_EXTERNAL`), sau đó import kết quả đã ffprobe/hash.
- Provenance ghi `external_manual`, provider claim do người dùng khai báo (`google_flow_user_declared`). Không giả response API.
- Không đọc cookie, không điều khiển trình duyệt, không tạo tài khoản, không hứa miễn phí — credit do tài khoản người dùng.

## Official Google API

Không có adapter nào được đăng ký. Lý do: chưa xác minh được hard free cap bằng chứng thực trên tài khoản;
giá Veo hiện hành là trả phí. `FREE_ONLY` chặn trước khi có bất kỳ network call nào. Không có fallback trả phí.

## Quyền và license output

Code license, weights license, LoRA/custom node license và quyền sử dụng output là **khác nhau**.
Không suy từ open-source code sang quyền dùng weights hay thương mại. Chỉ xuất bản khi `license_status` của profile đã xác minh cho mục đích dùng;
audio cần `audio_rights` APPROVED; người dùng chịu trách nhiệm kiểm tra trước khi đăng tải.
