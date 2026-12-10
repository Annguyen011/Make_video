# FREE AI VIDEO STUDIO — ĐẶC TẢ XÂY DỰNG ỨNG DỤNG V2.0

**Ngày:** 2026-12-09 · **Đối tượng:** AI Coding Agent có terminal và quyền ghi workspace.

**Tài liệu này thay thế toàn bộ blueprint Trạm Ký Ức cũ.** Xây dựng ứng dụng desktop đa nền tảng để người dùng tự nhập prompt + ảnh rồi tạo video bằng AI miễn phí/nguồn mở hoặc hạn mức miễn phí chính thức. Không xây dựng app nghiên cứu xu hướng, tự viết kịch bản, chatbot, SEO hoặc quản lý kênh YouTube. Tất cả chức năng phải làm việc thực tế; không chỉ tạo UI giả lập.

## 01. Chỉ thị triển khai cho AI Coding Agent

1. Đọc toàn bộ tài liệu này, AGENTS.md và examples trước khi sửa code. Nếu đã có repo, kiểm tra file, git diff, dependency, test hiện có; không xóa code hữu ích hay dữ liệu người dùng. Đặc tả mới ưu tiên khi mâu thuẫn với đặc tả cũ.
2. Viết code trực tiếp vào workspace, không chỉ trả về plan. Tạo skeleton, chạy từng milestone, test rồi ghi kết quả vào IMPLEMENTATION_STATUS.md. Mỗi milestone có tiêu chí hoàn thành ở mục 24.
3. Không tạo endpoint giả, không gắn nút bấm không hoạt động. Dữ liệu mô phỏng chỉ được dùng ở test và phải có nhãn DEMO. Clip zoom/pan bằng FFmpeg không được gọi là video AI sinh chuyển động.
4. Mọi model, API, node, SDK, hạn mức miễn phí phải kiểm chứng bằng docs chính thức tại lúc tích hợp; ghi phiên bản, URL, ngày kiểm tra vào docs/PROVIDERS.md. Không dùng endpoint reverse-engineer, cookies đăng nhập, token lấy từ trình duyệt, bypass CAPTCHA, tạo nhiều tài khoản, dịch vụ không cho automation, hay tự động thao tác qua giao diện web của hãng.
5. Mặc định FREE_ONLY=true, ALLOW_PAID=false, ALLOW_REMOTE_UPLOAD=false. Không gọi API phát sinh tiền, không yêu cầu thẻ tín dụng, không nâng gói, không mở rộng consent. Model local không mất phí API nhưng tốn điện, GPU, dung lượng và thời gian tải. Không khẳng định video AI online miễn phí vô hạn.
6. Không tự tải hàng chục GB model, cài driver, custom node không rõ nguồn hay khởi chạy compute dài nếu chưa được người dùng chấp thuận. Dùng phiên bản phụ thuộc tương thích được pin, ghi lại checksum/version ở lockfile. Model weights không đóng gói cùng bản cài.
7. Nếu không có GPU/model/API thật, hoàn thành UI, queue, import, mock tests và FFmpeg, nhưng ghi rõ REAL_AI_NOT_VERIFIED. Không đánh dấu thành công end-to-end AI bằng video giả. Không yêu cầu user mua API để hoàn thành MVP cơ sở.
8. Hỏi lại chỉ khi thiếu điều kiện cốt lõi hoặc cần quyền thao tác; tự chọn giá trị mặc định an toàn cho các quyết định khác. Không thay đổi OS hệ thống. Không publish video tự động.

## 02. Sản phẩm và phạm vi

Tên tạm: Free AI Video Studio (có thể đổi trong settings). Người dùng cá nhân, một máy tính, Windows 10/11 và Linux 64-bit, UI tiếng Việt. Mục đích: tạo video từ ảnh tĩnh bằng prompt điều khiển chuyển động; có chế độ chỉ prompt; tạo hàng loạt từ nhiều cặp ảnh/prompt; ghép clip đã sinh thành video dài; thêm âm thanh hợp lệ và xuất MP4.

### Use cases bắt buộc
- UC01: kéo thả ảnh JPG/PNG/WebP, nhập prompt tiếng Việt hoặc Anh, xem ảnh, chọn model tương thích, Generate → clip MP4 thật.
- UC02: chỉ nhập prompt (T2V) nếu model hỗ trợ; không yêu cầu ảnh giả để gọi I2V.
- UC03: một ảnh + một prompt + N biến thể (seed khác nhau), N từ 1–30.
- UC04: nhiều ảnh + một prompt chung, mỗi ảnh tạo một clip độc lập, giữ thứ tự chọn ảnh.
- UC05: nhiều cặp ảnh/prompt từ CSV/JSON, mỗi dòng là một cảnh, có override tham số. Cho phép sửa trước khi enqueue.
- UC06: chọn clip thành công hoặc import clip có sẵn, sắp thứ tự, trim, nối, xuất một video 9:16 hoặc 16:9.
- UC07: theo dõi job, dừng, hủy, retry lỗi, mở thư mục, xem preview, copy prompt, dùng lại cấu hình. Đóng app rồi mở lại không mất hàng đợi.
- UC08: tự động chọn provider đã cài, miễn phí, tương thích, đủ tài nguyên; nếu không có thì hướng dẫn setup, không sinh demo giả thay cho AI.
- UC09: thêm nhạc/SFX do người dùng nhập và có quyền sử dụng; mặc định không nhạc. Xuất bản không nhạc.
- UC10: thiết lập ComfyUI local hoặc remote riêng do người dùng quản lý, model/workflow profile, health check, phiên bản, license.

### Không thuộc MVP
Tự nghiên cứu mạng xã hội, tự tạo prompt từ xu hướng, tự viết kịch bản, upload YouTube, đăng hàng loạt, tải video từ TikTok, huấn luyện model, editor timeline đa track chuyên nghiệp, thanh toán, SaaS nhiều user. Tùy chọn dịch prompt local có thể làm sau, OFF mặc định. Không bắt buộc tài khoản online để chạy local.

## 03. Công nghệ và kiến trúc đã chọn

Python + PySide6 (Qt Widgets) cho desktop native, SQLAlchemy 2.x + SQLite + Alembic cho lưu dữ liệu, Pydantic cho validation, httpx cho ComfyUI API, websocket client tùy chọn, Pillow cho ảnh, FFmpeg/ffprobe là executable riêng, pytest/pytest-qt cho test, keyring hệ điều hành cho secret. Chọn Python 3.11 hoặc 3.12 dựa vào tương thích thực tế; pin một version đã chạy. ComfyUI chạy process/môi trường Python riêng; app không import torch hoặc model vào GUI process. Đóng gói app bằng PyInstaller (onedir trước); build trên từng OS. Không nhúng ComfyUI/model/FFmpeg nếu license/driver chưa được xử lý, chỉ hướng dẫn cài và chọn executable. Đọc LGPL/GPL và license từng dependency khi phân phối.

```mermaid
flowchart TD
  U[PySide6 desktop UI] --> A[Application services]
  A --> D[(SQLite + migrations)]
  A --> F[Asset store]
  A --> Q[Persistent job scheduler]
  Q --> R[Provider router / free-only policy]
  R --> C[ComfyUI adapter]
  R --> H[Optional official free API adapter]
  C --> W[Wan / LTX local workflow]
  H --> V[Remote service if permitted]
  W --> P[Download and verify raw video]
  V --> P
  P --> M[FFmpeg normalization / merge / audio]
  M --> E[MP4 + provenance manifest]
  E --> U
```

Layer: domain pure types + transitions; application orchestrates; infrastructure DB/provider/files/FFmpeg; presentation PySide6. UI thread chỉ xử lý giao diện, signals/slots chuyển DTO bất biến; network, ffmpeg, checksum và IO nặng nằm trong worker thread/process. Mỗi DB thread tạo session riêng. Worker asyncio loop riêng hoặc QThread có loop, không block main thread, đóng app gracefully. Không cần server REST riêng cho app một user; API ở mục 11 là API nội bộ. Không dùng Redis/Docker bắt buộc.

## 04. Cấu trúc repo phải tạo

```text
free-ai-video-studio/
  AGENTS.md
  README.md
  IMPLEMENTATION_STATUS.md
  pyproject.toml
  lockfile
  .env.example
  .gitignore
  docs/
    FREE_AI_VIDEO_STUDIO_SPEC.md
    PROVIDERS.md
    USER_GUIDE.md
    LICENSE_NOTICES.md
  src/free_video_studio/
    __main__.py
    config.py
    domain/{models,states,errors,policies}.py
    application/{generation,batch,queue,router,assets,export,recovery}.py
    infrastructure/
      db/{models,session,repositories,migrations}.py
      providers/{base,comfyui,workflow_registry,manual_import}.py
      media/{probe,images,ffmpeg,audio,assembly}.py
      storage/{paths,atomic,manifest}.py
      hardware.py
      secrets.py
      logging.py
    ui/{main_window,create_page,batch_page,queue_page,library_page,compose_page,providers_page,audio_page,settings_page}.py
    ui/widgets/{image_drop,prompt_editor,video_preview,job_card,validation_banner}.py
    resources/{icons,styles,translations}/
  workflows/<profile_id>/{workflow_api.json,profile.json,README.md}
  tests/{unit,integration,e2e,fixtures}/
  scripts/{dev_setup,run,check_environment,build}.<os suffix>
```

Dùng __init__.py hợp lệ. workflows chỉ chứa graph thực tế đã xác minh; nếu chưa export được graph từ ComfyUI thì chỉ có README và template binding schema, không tạo graph giả. Không commit model, token, DB cá nhân, ảnh/video người dùng, log chứa dữ liệu nhạy cảm. Thư mục data riêng theo QStandardPaths.AppLocalDataLocation hoặc thư mục user chọn.

## 05. Màn hình và hành vi chi tiết

### 5.1 Create — Tạo video (màn hình mặc định)

```text
┌ Free AI Video Studio ────────────── Local engine: trạng thái ┐
│ Tạo video │  Ảnh đầu vào [Kéo ảnh / Chọn file]  │ Preview    │
│ Hàng loạt │  Prompt [________________________] │ ảnh / clip │
│ Hàng đợi  │  Negative prompt [tuỳ chọn]        │            │
│ Thư viện  │  Chế độ: I2V / T2V                 │ Tiến trình │
│ Ghép clip │  AI: Auto / model khả dụng          │ Log rút gọn│
│ AI/Models │  Tỷ lệ, thời lượng, FPS, seed       │            │
│ Âm thanh  │  Số biến thể [1]                   │ [Mở file]  │
│ Cài đặt   │  [TẠO VIDEO] [LƯU PRESET]           │ [Xuất MP4] │
└────────────────────────────────────────────────────────────┘
```

- Khi chọn I2V: bắt buộc ảnh và prompt không rỗng. T2V: chỉ prompt. Prompt tối đa 8.000 ký tự mặc định, còn giới hạn model theo capability; không âm thầm cắt. Negative prompt tùy model, disable nếu không hỗ trợ. Prompt gốc được lưu nguyên văn, không dịch/sửa tự động. Nếu dịch local bật, hiển thị bản dịch để duyệt trước; lưu cả hai.
- Ảnh thumbnail đúng hướng EXIF, hiện kích thước, định dạng và nút xóa. Khi crop, xem trước vùng cắt. Chọn Fit (pad) mặc định, Fill (crop) tùy chọn; không kéo méo ảnh. Không upload ảnh đi đâu khi chọn file.
- Danh sách model có tên, trạng thái Ready/Missing/Unreachable/Unsupported/Unverified/Disabled, local hoặc cloud, phí API 0 hay chưa xác minh, capability và nguồn license. Không mặc định chọn model chưa sẵn sàng. Auto giải thích model được chọn trước khi enqueue.
- Video input controls: ratio 9:16 mặc định, 16:9, 1:1 (chỉ nếu profile hỗ trợ); native resolution 480p draft/720p high hoặc giá trị model hỗ trợ; export 1080x1920 tùy chọn (upscale không phải native). Duration draft ~3–5 giây; hiển thị danh sách độ dài native thực sự. FPS native do model quy định; output FPS 24/30 tùy chọn. Seed random (lưu giá trị cụ thể) hoặc số trong giới hạn provider; advanced steps, guidance chỉ hiện khi có binding.
- Generate gọi validation + preflight, tạo job bền vững rồi chuyển trạng thái queue. Không block UI. Disable double-click cho cùng request; tạo idempotency key. Cancel không được hiển thị thành công ngay khi chỉ gửi yêu cầu hủy.
- Preview dùng QtMultimedia nếu codec hỗ trợ; fallback mở player mặc định và nút mở thư mục; không render video trong UI thread. Hiện rõ native size/FPS, export size, duration thật, model, seed, trạng thái license; phân biệt AI, imported, FFmpeg preview.

### 5.2 Batch — Hàng loạt

Ba tab: Variations (1 ảnh/prompt → N seed), Multi-image (mỗi ảnh → 1 clip chung prompt), CSV/JSON (mỗi dòng độc lập). Tối đa 30 job mỗi lô mặc định, cấu hình được với xác nhận. Grid cột STT, ảnh, prompt, model, duration, ratio, seed, validation, trạng thái. Drag reorder, add/delete row, duplicate, apply default to selected, preview crop, chọn thư mục xuất. Validate tất cả, đánh dấu dòng lỗi; mặc định reject cả import lỗi để tránh enqueue nhầm, có nút chỉ enqueue dòng hợp lệ với xác nhận. Batch confirm hiện số clip, giới hạn concurrent, dung lượng dự kiến nếu có dữ liệu, phí API = 0 với local; unknown không gắn 0. Không dự đoán ETA không có dữ liệu benchmark. Hàng đợi tiếp tục các job độc lập dù 1 job lỗi. Pause batch chỉ dừng job mới, không giả vờ pause inference đang chạy.

### 5.3 Queue — Hàng đợi

Filter theo batch/model/state; card hiện progress nếu provider có số đo thật (otherwise indeterminate), bước hiện tại, elapsed, error code, retries, output. Cancel một job/batch, pause/resume dispatch, retry job lỗi (attempt mới giữ job gốc), copy diagnostics đã redacted. UI lấy snapshot khi mở lại, cập nhật bằng signal. Có cảnh báo khi service đang thực thi job bên ngoài app.

### 5.4 Library — Thư viện

Danh sách video thumbnail, tìm prompt, lọc model/ngày/AI vs imported vs preview. Mở clip, export copy, open folder, reuse settings, add to assembly, delete có confirm và kiểm tra tham chiếu. Không tự xóa bản gốc. File mất trên disk hiển thị MISSING, cho locate/reimport hoặc render lại. Không tự nhận file khác cùng tên là output cũ nếu checksum lệch.

### 5.5 Compose — Ghép video

Chọn nhiều clip từ thư viện hoặc import MP4/WebM/MOV đã validate; thứ tự kéo thả; in/out trim; tổng thời lượng dự kiến; ratio/output size/FPS; cut nối thẳng mặc định, fade tùy chọn sau MVP. Nhạc tùy chọn, âm lượng, preview, export MP4. Không kéo dài video AI 5s thành 60s rồi gọi là 60s AI mới. Với video dài, người dùng tạo nhiều cảnh rồi ghép (ví dụ 10 clip × 5s ≈ 50s trước trim). Extend bằng frame cuối chỉ bật nếu provider thực sự hỗ trợ và user chọn, không bảo đảm continuity.

### 5.6 AI & Models

- Setup wizard: kiểm tra FFmpeg, disk, OS, GPU/RAM; chọn địa chỉ ComfyUI mặc định http://127.0.0.1:8188; Test connection; xem GPU qua system_stats nếu có; chọn workflow profile; detect model/node; test generation nhỏ nếu user chấp thuận.
- Hiện model download official URL, thư mục, dung lượng nếu xác minh, license, hướng dẫn install. Không auto install arbitrary custom nodes. Không tự nhận model READY chỉ vì file tên đúng; preflight graph + node schema + model list + smoke test trạng thái riêng.
- Có Import API workflow JSON + binding wizard cho advanced user. Workflow graph là code-like configuration, chỉ dùng graph tin cậy và review class_type. Partner/API nodes mặc định cấm. Không cho workflow local chạy cloud node ngầm.
- Optional remote endpoint: chỉ server do user quản lý hoặc official documented API được phép; consent cụ thể về gửi ảnh/prompt, lưu credential keyring. Hiện domain, mode và tình trạng chi phí/quota. Nếu không xác minh free thì disable trong FREE_ONLY.

### 5.7 Audio và Settings

Audio library: import nhạc/SFX, title, artist, source URL, license type, attribution text, evidence file, sha256, review status. Không tự scrape YouTube Audio Library hoặc tải audio từ video. Settings: data dir, export dir, FFmpeg/ffprobe path, engine URL, GPU concurrency, network timeouts, free-only (locked MVP), consent, dark/light theme, log retention, backup. Đổi data dir cần migrate có xác nhận, không mất dữ liệu. Không hiển thị full API key. Nút kiểm tra dependency và mở hướng dẫn setup.

## 06. Danh sách engine và chiến lược miễn phí

| ID | Engine | Mode | Yêu cầu |
|---|---|---|---|
| comfy.wan22.5b | Wan2.2 TI2V 5B qua ComfyUI | I2V,T2V | Ưu tiên MVP thật; graph chính thức, model đã tải |
| comfy.wan22.14b.i2v | Wan2.2 I2V A14B | I2V | Sau 5B; GPU/RAM/disk phù hợp |
| comfy.ltx | LTX-Video phiên bản được xác minh | I2V/T2V theo graph | Sau 5B; kiểm tra license từng weight |
| remote.official.<name> | API chính thức | Theo capability | Disabled đến khi có docs và xác minh hard free cap |
| import.manual | MP4 có sẵn | Import | Không phải AI provider, luôn ghi imported |
| test.fake | Fake provider | Tests only | Chỉ fixture, không xuất hiện trong danh sách production |

ComfyUI là engine/workflow host, không phải một model video. Wan/LTX là model. Không coi web UI miễn phí của Kling/Hailuo/Flow là API miễn phí. Có thể thêm nút mở website chính thức trong browser để user thao tác thủ công, sau đó import kết quả; đó KHÔNG phải tích hợp tạo video tự động. Không dùng cookie/session web để tạo video.

**Quan trọng:** Hugging Face Inference Providers tài liệu main tại thời điểm kiểm tra ghi tài khoản free không có monthly credits; không tích hợp làm provider free mặc định. Một số trang cache cũ có thông tin khác. Không mặc định ZeroGPU/Spaces công cộng là API sản xuất hàng loạt miễn phí. Nếu muốn thêm Space/API cụ thể, xác minh chủ sở hữu cho phép sử dụng programmatic, quota, quyền output, không tự trả phí, giới hạn tải và quyền riêng tư trước; nếu thiếu thì không thêm.

### Hardware preflight
- Kiểm tra OS, RAM còn trống, disk đủ chỗ tải weights + cache + output, GPU type/driver qua nguồn tin cậy, VRAM dedicated (không nhầm RAM shared với VRAM dedicated), engine stats. Unknown phải ghi Unknown, không bịa chỉ số.
- Wan 2.2 5B tài liệu ComfyUI mô tả có thể phù hợp 8 GB VRAM với native offload; repo Wan CLI mô tả ví dụ 720p cần ít nhất 24 GB VRAM. Hai cấu hình khác nhau. Không bảo đảm 8 GB chạy được mọi preset/máy. AMD/iGPU/CPU phụ thuộc hỗ trợ runtime/driver và có thể rất chậm hoặc không chạy được. Không tự cài CUDA cho AMD. Không suy diễn máy user hiện tại có GPU đủ mạnh.
- Khi không có GPU phù hợp: cho kết nối một máy khác user sở hữu, dùng free API đã xác minh nếu thật sự có, hoặc import thủ công. Cho phép CPU chỉ nếu model/runtime hỗ trợ và user đồng ý thử; không tự chạy 30 job CPU.
- Benchmark 1 clip ngắn trước khi batch, lưu model/profile/hardware/time/peak memory nếu đo được. Cài đặt worker GPU concurrency mặc định 1. OOM: đưa ra lựa chọn preset thấp hơn, không tự đổi prompt/ratio hoặc retry vô hạn.

## 07. Data contracts

```python
class GenerationRequest:
    mode: Literal['i2v', 't2v']
    prompt: str
    image_asset_id: UUID | None
    negative_prompt: str | None
    provider_id: str | Literal['auto']
    profile_id: str | None
    aspect_ratio: Literal['9:16','16:9','1:1']
    preset: Literal['draft','balanced','high']
    native_duration_ms: int | None  # supported value or profile default
    seed: int | None               # null means generate once and persist
    image_fit: Literal['pad','crop']
    export_preset: Literal['native','shorts1080','landscape1080']
    export_fps: int | None
    keep_generated_audio: bool     # default false; subject to rights gate
    free_only: Literal[True]
```

Pydantic strict validation, extra fields forbid for API import. No `eval`. UUID IDs refer to DB assets, never arbitrary local paths in job request. Validate cross fields: I2V requires image, T2V no image; ratio/preset/duration/seed/negative prompt and dimensions must be supported by actual profile. Resolve exact model request (effective width/height, frames, FPS, model revision, workflow hash, seed, translated prompt if consented) before submission. Persist both requested/effective JSON; never silently substitute different model or mode. Native frame count/duration formulas follow workflow (may have frame count alignment and time base); use ffprobe actual output as source of truth. When user chooses 1080 export, show actual native resolution separately.

```python
class Capabilities:
    provider_id: str
    modes: set[str]
    profiles: list[ProfileSummary]
    pricing: Literal['local_no_api_fee','verified_free_cap','paid','unknown']
    health: Literal['ready','missing','unreachable','unsupported','unverified','disabled']
    supports_cancel: bool
    supports_progress: bool
    supports_remote_recovery: bool
    data_location: Literal['local','user_managed_remote','third_party']
    docs_url: str
    license_reference: str | None
    checked_at: datetime
```

Internal provider results: submission {external_id, accepted_at, provider_id}; snapshot {state, stage, progress nullable, message, retry_after nullable}; result {raw_files, metadata, usage nullable}; exceptions typed with code, retryable, safe message, ambiguous_acceptance bool. Provider status not equivalent app status (raw video exists ≠ export validated).

## 08. Database schema and persistence

All ids UUID, UTC ISO-8601 timestamps, schema_version migrations. SQLite WAL where supported, foreign_keys ON, busy_timeout, short transactions; no transaction around network/FFmpeg. Index job status/created, batch_id, asset sha256, provider external id. Unique constraints noted below. Store paths relative to workspace; path resolution validated.

| Table | Fields / constraints |
|---|---|
| assets | id, kind image/video/audio/evidence, relative_path, sha256, bytes, mime, width, height, duration_ms, source_type, created_at, deleted_at; unique path; dedupe by sha256+kind optional |
| provider_profiles | id, provider_id, display_name, config_json (no secret), workflow_hash, model_revision, capabilities_json, license_ref, enabled, checked_at |
| batches | id, name, mode, defaults_json, status, paused, created_at, updated_at |
| jobs | id, batch_id nullable, ordinal, state, request_json, effective_json, input_asset_id nullable FK, selected_profile_id, progress nullable, stage, error_code nullable, version, idempotency_key unique, created_at, updated_at |
| attempts | id, job_id FK, attempt_no unique per job, external_id nullable, state, lease_owner, lease_expires_at, heartbeat_at, submitted_at, ended_at, error_code, raw_asset_id nullable, response_meta_json redacted |
| job_events | sequence integer PK, job_id, attempt_id nullable, from_state, to_state, message, meta_json redacted, created_at |
| outputs | id, job_id nullable, assembly_id nullable, raw_asset_id nullable, final_asset_id FK, origin ai/imported/preview, native_meta_json, final_meta_json, manifest_relative_path, created_at |
| assemblies | id, name, output_config_json, state, created_at, updated_at |
| assembly_items | assembly_id FK, position, video_asset_id FK, in_ms, out_ms; unique(assembly_id,position) |
| audio_rights | id, asset_id FK, source_url, title, artist, license_type, evidence_asset_id, attribution, status, checked_at, reviewer, notes |
| presets | id, name, config_json, created_at, updated_at |
| app_settings | key PK, value_json, updated_at |

Storage layout:
```text
workspace/
  studio.sqlite3
  assets/{images,videos,audio,evidence}/<uuid>.<ext>
  jobs/<job_id>/<attempt_no>/{input.json,workflow.json,raw.part,raw.mp4,render.part.mp4,final.mp4,manifest.json}
  assemblies/<assembly_id>/{manifest.json,final.mp4,no_music.mp4}
  exports/
  logs/
  backups/
```

File write to temporary same filesystem then fsync as practical and os.replace; verify with ffprobe/decode before publish output. DB records and filesystem cannot share transaction: reconcile on startup; orphan temp quarantine/cleanup with retention and no deletion of live jobs. Backup SQLite via SQLite backup API, not simply copying active WAL database; include manifests and assets, verify restore on copy. Deletion checks FK references and never follows symlinks outside root.

## 09. Job state machine, recovery, concurrency

```text
QUEUED -> VALIDATING -> PREPARING -> SUBMITTING -> GENERATING
   -> DOWNLOADING -> VERIFYING -> POSTPROCESSING -> SUCCEEDED
Any nonterminal -> CANCEL_REQUESTED -> CANCELLED (confirmed/local stopped)
Any active -> RETRY_WAIT -> QUEUED (only known safe retry)
Any active -> FAILED (typed terminal failure)
SUBMITTING/GENERATING -> RECONCILE_REQUIRED (unknown remote acceptance/result)
```

Additional terminal states: FAILED, CANCELLED, SUCCEEDED. RECONCILE_REQUIRED non-dispatchable until manual or verified reconciliation. Batch derived state: QUEUED/RUNNING/PAUSED/COMPLETED/PARTIAL_FAILED/FAILED/CANCELLED/NEEDS_REVIEW based on children, with explicit rules: all succeeded completed; mixed terminals including successes partial_failed unless all cancelled; nonterminal reconcile with no active/queued needs_review; pause when no active and pending exist. Never count cancelled as successful.

Worker pseudocode:
```
claim queued eligible job using atomic compare-and-set/version + lease
persist request snapshot and attempt before any external side effect
validate asset hash, provider readiness, free policy, consent, workflow
prepare normalized input / resolved settings / seed
write SUBMITTING and durable submission intent
submit once, record external id immediately
if acceptance ambiguous: RECONCILE_REQUIRED; no blind duplicate submit
poll / subscribe to provider; heartbeat; handle cancellation
retrieve output to .part, verify media / hash, atomic rename
normalize or merge through ffmpeg, verify final output
commit outputs + state SUCCEEDED in DB, emit update
on typed failure: classify, retry only safe, release lease, log redacted
```

- Lease defaults 60s, heartbeat 15s, configurable. Single app instance workspace via OS lock; claim atomic update WHERE state='QUEUED' AND version=..., no parallel duplicate. One active GPU job per engine by default; remote concurrency according to limits. UI reorder queued jobs only; per-batch pause. No duplicate submissions from double-click (unique idempotency key).
- Retry: network GET/poll/download transient failures up to 3 attempts with backoff + jitter; respect Retry-After. POST generation only retry when known not accepted or provider has verified idempotency. A connection timeout after submit can have accepted job; mark reconcile, inspect queue/history using saved IDs or verified correlation; otherwise ask user; do not assume safe retry.
- Reopen: if external id exists, query provider history/queue then resume stage. If raw file valid and output missing, resume postprocess, not regeneration. If completed final exists but DB not committed, validate manifest/checksum then recover idempotently. If provider lost history and outcome unknown, needs review. Preserve event history. If process crash, expired lease alone is not permission to resubmit.
- Cancel: queued -> local cancelled; running remote call cancel only if scoped; if engine global interrupt only on dedicated app-owned instance with verified active job and no outside work; otherwise request user or wait safely, never interrupt another user's job. Confirm cancel acknowledgement/status before CANCELLED. FFmpeg subprocess cancellation terminate/kill own process tree, cleanup partial. App exit default stops new dispatch and gives user option to keep running or exit safely with resumable state; never kill external ComfyUI server.
- Progress actual node events or stage labels, not fabricated percent. 100% only after final validation. Elapsed actual monotonic; ETA optional from measured local benchmark, labeled estimate.

## 10. Provider router và chính sách chi phí

Define `VideoProvider` interface (async): `health()`, `capabilities()`, `validate(resolved_request)`, `submit(resolved_request, attempt_context)`, `status(external_id)`, `fetch_result(external_id, target_dir)`, `cancel(external_id)` (optional), `reconcile(attempt_context)` (optional). Không truyền UI widget vào provider. Mỗi adapter khai báo support, timeout và typed errors; SDK exceptions được chuyển thành lỗi domain.

Auto selection:
1. Lấy profiles enabled; filter mode, ratio, requested native duration/resolution/negative prompt, compatible model/node/driver, available disk, consent and ready status. Unknown capability không coi là supported.
2. Filter license chấp nhận cho intended use; free-only chỉ cho local no API fee hoặc verified free cap không tự động tính phí. Remote user-managed phải consent, không khẳng định hosting miễn phí nếu không kiểm chứng. Không chọn third-party API nếu quota/price unknown. Không tự động fallback paid.
3. Xếp local đã smoke test trước, ưu tiên model nhẹ theo benchmark, sau đó model khác local, cuối cùng remote free hợp lệ đã consent. Nếu user explicit provider thì không silently đổi. Sắp xếp deterministic bằng priority/profile id. Hiện lý do chọn và hạn chế.
4. Với cloud, nếu sau này có: reserve quota trước submit bằng giao dịch atomic, đối chiếu documented provider limit; chỉ enable nếu có cơ chế hard stop không phát sinh phí ở phía provider. App-side estimate đơn thuần không bảo đảm $0. Rate limit 429, quota exhausted → block/hold, không rotate account. Không giả định miễn phí khi 402/403.
5. Mỗi job lưu `provider_selected`, `model_revision`, `cost_policy`, `pricing_evidence`, timestamp. Không gọi external compute trước khi toàn bộ checks pass. Không tự đổi model giữa batch đã confirm; đề xuất thay đổi cho job chưa chạy.

## 11. API nội bộ cho UI

Use application service commands/queries, không dựng REST server vô ích. Ví dụ contracts async hoặc dispatch qua worker signals:

| Service method | Input | Output / side effect |
|---|---|---|
| assets.import_image | Path + fit config | AssetDTO + thumbnail; no upload |
| providers.refresh | provider/profile id | HealthDTO, capabilities, diagnostics |
| providers.preflight | GenerationRequest | ResolvedPlan + warnings / typed errors |
| generation.enqueue | request + idempotency_key | JobDTO, durable queue |
| batch.preview_import | CSV/JSON + selected root | list rows/errors, no enqueue |
| batch.enqueue | validated rows + confirmation | BatchDTO, atomic jobs insert |
| queue.list | filter, cursor, limit | paginated JobDTO |
| queue.cancel | job_id | accepted/unsupported/terminal |
| queue.retry | job_id | attempt scheduled if safe |
| queue.pause_batch / resume_batch | batch_id | BatchDTO |
| library.list / get | filters/id | OutputDTO + file existence |
| library.reuse | output id | original requested settings |
| assembly.save | ordered clip IDs + trim + export config | AssemblyDTO |
| assembly.render | assembly id + idempotency | render job |
| audio.import / review | file + rights metadata | AudioDTO + review status |
| export.copy | output id + selected path | copy actual file, overwrite confirmation |
| settings.update | allowlisted fields | validated changes |

Events via Qt signal queue: job_changed(job_id, version), batch_changed(batch_id), provider_changed(profile_id), output_ready(output_id), notification(code, message). UI ignores stale lower versions; reload DB snapshot when events missed. Pagination 50 rows. UI error display vi text plus machine code. Services never leak raw tracebacks/secrets to UI.

## 12. ComfyUI tích hợp thật (bắt buộc cho MVP AI)

### 12.1 Setup manually verified
- Cài ComfyUI từ repo/installer chính thức cho OS/GPU đúng tài liệu, chạy riêng ở localhost. Với CLI, xem help phiên bản đã cài để xác minh flags, bind loopback; không expose port Internet.
- Mở official Wan2.2 5B workflow template, tải đúng model files theo documentation. Tài liệu tại ngày kiểm tra nêu `wan2.2_ti2v_5B_fp16.safetensors` (diffusion_models), `umt5_xxl_fp8_e4m3fn_scaled.safetensors` (text_encoders), `wan2.2_vae.safetensors` (vae). Xác minh lại tên, hash/size/revision từ official model repo. Không tự tải nếu chưa chấp thuận.
- Bật Load Image node và route I2V theo template; test với ảnh được phép dùng, prompt đơn giản. Export workflow dạng API format (không phải graph canvas format); lưu bản đã chạy ở workflows/<id>/workflow_api.json. T2V profile export riêng nếu graph khác. Không đoán node ID, sampler params, output node.
- Workflow profile metadata gồm graph SHA256, ComfyUI version/commit, required node classes, model filenames/revisions/license refs, supported settings, output node IDs, binding map. Test lại khi graph/model/runtime đổi. Khóa profile revision cho mỗi job đang xếp hàng.

### 12.2 HTTP lifecycle
Các route dưới đây từ docs ComfyUI; kiểm chứng response shape từ server version thực tế, test fixture lấy từ instance do developer quản lý.

1. GET `/system_stats` + `/object_info` (hoặc class-specific), `/models/{folder}` nếu được hỗ trợ; check server, required class inputs, model choices. API health không đồng nghĩa GPU ready; chạy real smoke test riêng.
2. POST `/upload/image` multipart `image`, `type=input`, tên nội bộ UUID, `overwrite=false` nếu version hỗ trợ; parse actual response (name/subfolder/type). Gửi normalized image, không gửi đường dẫn tuyệt đối. Cache upload reference theo asset hash + engine identity, validate existence nếu reuse. Không ghi đè ảnh khác.
3. Clone API graph; apply bindings bằng validated node ID + input name, type-safe; đưa positive/negative prompt, image filename, seed, size, length/FPS chỉ khi mapped. Nếu missing mapping, incompatible schema, unmapped field -> validation error, không gọi submit. Không dùng string substitution toàn JSON làm sai quote/Unicode. Không cho graph thêm network/API nodes tùy ý.
4. POST `/prompt` JSON `{ "prompt": <api graph>, "client_id": <uuid> }` theo docs/version. Persist submission intent trước call. Parse `prompt_id` và node_errors; 4xx node validation -> fail actionable. Không coi HTTP 200 là thành công cuối. Lưu external id ngay khi nhận. Nếu timeout ambiguous -> reconcile, không submit lại.
5. Poll GET `/history/{prompt_id}` và `/queue`; optional WS `/ws?clientId=...` theo protocol version, filter by matching prompt id; WS disconnect -> poll fallback. Poll ~2s ban đầu, backoff tối đa 10s khi lâu, configurable. Timeouts read/connect và total job separate; no busy-loop. Parse execution error, interrupted status, completed actual result. UI chỉ hiển thị tiến độ đo thật.
6. Lấy output descriptor từ configured output nodes của history (có thể videos/gifs/images hoặc type khác tùy node). Không hardcode mọi video nằm trong `images`. Chỉ accept media descriptor thuộc prompt id và output node profile; validate filename/subfolder/type, reject traversal and unexpected hosts. GET `/view?filename=...&subfolder=...&type=output` nếu route/version/node hỗ trợ file video. Nếu node output local path, chỉ đọc dưới trusted configured output root cho same-host instance; remote không đọc local path. Stream download giới hạn bytes và MIME, ffprobe kiểm tra thực. Nếu API không trả MP4 nhưng có video WebM/GIF, transcode theo policy; nếu chỉ có ảnh rời, cần profile explicit frame sequence ordered + FPS mới assemble; không tự gọi ảnh tĩnh là video AI.
7. Cancel pending by queue delete scoped ID nếu server version hỗ trợ; `/interrupt` có thể global. Chỉ dùng theo quy tắc mục 09. Không clear all queue/history. Không chạy command tùy ý trên server.
8. Reconcile `prompt_id` trên startup, compare queue/history. Không xóa raw của ComfyUI bên ngoài workspace tự động.

### 12.3 Workflow binding schema

Ví dụ `profile.template.json` trong examples là template chưa chạy; phải thay placeholders bằng giá trị từ graph thật. Required mapping `positive_prompt`, `seed` (nếu configurable), `image` cho I2V; `negative_prompt`, width, height, frames, FPS tùy graph. Profile có native presets với width/height/frames/fps hợp lệ; nếu graph cố định, không expose setting khác. Binding shape `{node_id, input_name, value_type}`. Đối với graph input link `[node_id, index]`, không ghi scalar lên link trừ khi profile có explicit validated rewrite. `output_node_ids` required. Profile validation phải reject placeholder, unresolved graph, graph hash mismatch, unknown nodes, paid partner nodes và license unknown đối với production use. Có thể lưu unverified profile để setup nhưng disable Generate.

### 12.4 Model license và profile revision

Lưu code license, weights license, any custom node license và intended use separately. Wan repo ghi Apache-2.0 nhưng vẫn kiểm tra license cụ thể của weights/checkpoint/repackaged artifact; LTX phiên bản khác nhau có thể có điều khoản khác. Không suy từ mã nguồn mở sang mọi model đều được dùng thương mại. `license_status=verified_for_intended_use|unknown|restricted`. Unknown/restricted block production export; test riêng với consent nếu terms cho phép. Model update chỉ dùng sau smoke test. Không auto replace model của job đang chạy.

## 13. Image processing và validation

- Nhận JPG/JPEG, PNG, WebP static; animated WebP reject hoặc hỏi chọn frame (MVP reject). Max file 25 MiB, max pixels 40 MP mặc định, reject truncated/decompression bomb/corrupt/invalid magic bytes; không tin extension. Pillow `verify`, reopen/load; EXIF transpose; convert RGB, flatten transparency trên nền chọn (default neutral dark), strip EXIF GPS/metadata khỏi normalized copy. Bản gốc lưu local nếu user import, không upload raw metadata.
- Validate file regular, not symlink escape. Hash SHA256 streaming, copy immutable asset into workspace, safe generated filename. Existing same hash optional reuse. Không sửa file người dùng.
- Model profile defines allowable dims/alignment. Fit to canvas bằng pad hoặc crop, preview chính xác; use LANCZOS or bicubic. Native resolution khác final ratio do model alignment: show actual dimensions, pad/crop final per user choice. Không kéo giãn.
- Optional last frame chỉ khi profile supports FLF2V; MVP 1 image/clip. Multi-image mode tạo mỗi ảnh một clip, không coi nhiều ảnh là model multi-frame conditioning.
- Unicode prompts (Việt) giữ nguyên; app không bắt user dịch. Model có thể hiểu English tốt hơn tùy model; optional manual alternate prompt editable. Negative prompt không supported → disable và báo rõ, không gộp ngầm vào positive.

## 14. FFmpeg media engine

Mục tiêu final MP4 H.264 (libx264 nếu installed), yuv420p, CFR 24 hoặc 30, AAC 48 kHz stereo nếu có audio, +faststart. Probe capabilities bằng `ffmpeg -version`, `-encoders`, `-filters`; nếu libx264 absent, báo hướng dẫn cài build phù hợp hoặc supported hardware encoder đã test; không tự tải executable không rõ nguồn.

- Gọi subprocess với list args, shell=False, timeout configurable, log stderr giới hạn, progress pipe nếu có. Không đưa raw prompt vào shell/filter expression. Absolute paths validated in workspace. `-nostdin`, capture exit code. Dùng unique temporary filename có extension `.mp4`, không ghi đè output user. Không truyền input URL vào FFmpeg; local files only, restrict protocols where practical. Không xử lý playlist/network sources.
- Probe: `ffprobe -v error -show_streams -show_format -of json INPUT`. Xác định actual video stream count, width/height, rotation, SAR, avg_frame_rate, duration, codec, audio streams. Validate finite positive duration, nonzero frames or decode check; file max configurable. Reject missing video, corrupt, unsupported formats. Không dùng extension để kết luận valid.
- Ví dụ chuẩn hóa 9:16 bằng pad (thay width/height/fps bằng validated integers):
```bash
ffmpeg -nostdin -y -i INPUT -map 0:v:0 -an -vf 'scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p' -c:v libx264 -preset medium -crf 20 -movflags +faststart TEMP.mp4
```
Đây là command minh họa; implementation dùng argument array không có shell quotes, xử lý rotation đúng một lần, scale đảm bảo even dims, test Windows paths. Fill: scale increase + crop, preview. Upscale không sinh chi tiết thật. Native preset có thể giữ size/fps sau khi kiểm tra và normalize SAR. Không dùng frame interpolation mặc định.
- Mặc định strip audio generated từ raw clip, kể cả có audio; giữ raw riêng để provenance. Nếu rights approved và user chọn keep audio, normalize/mix qua audio policy, ghi manifest. Bản no_music phải không chứa nhạc lẫn trong source clip chưa tách; nếu không thể tách, strip toàn audio và báo rõ.
- Ghép: trim theo in/out đã validate (0 <= in < out <= duration), re-encode frame accurate khi cần; normalize từng đoạn về cùng codec/size/fps/pixel format/time base. Có thể concat demuxer khi streams compatible, file list nội bộ chỉ đường dẫn generated relative an toàn (`-safe 1`); nếu không, concat filter/re-encode. Không dùng file list chứa raw user names không escaped. Audio: nếu clip silent, default nối video không audio; nếu giữ source audio hợp lệ cần normalize sample rate/channels + silent track cho clip thiếu audio, sync. Không stretch clip. Output duration ≈ sum trims tolerance theo frame rounding. Preserve order.
- Thêm music local approved: trim/loop if user explicitly allows; fade optional; volume default 0.15, adjustable; never exceed clipping. If mixing, use `amix` with explicit duration, normalize/limiter as needed; pad/trim audio to video duration. `-shortest` chỉ khi audio/video length đã được tính chính xác, không để nhạc ngắn cắt mất video. Tạo no_music output từ clean video track; output main chỉ khi audio gate passes. Nếu audio invalid, offer render silent, không âm thầm chọn nhạc khác.
- Final validation: ffprobe duration/dim/codec/FPS; decode first/last frames và optional full decode for small clips (`ffmpeg -v error -i INPUT -f null -`); verify playable preview, bytes > 0, SHA256. Atomic rename then register. Output file metadata thực tế, never claim native 1080p nếu upscale. Không thêm watermark app trừ demo explicit. Không xóa watermark nhà cung cấp trái điều khoản.

## 15. Âm thanh và YouTube Shorts

Default audio_mode NONE. Không cần TTS, nhạc AI, auto download music cho MVP. User có thể chọn import MP3/WAV/SFX từ YouTube Audio Library hoặc nguồn có quyền rõ ràng. UI mở https://www.youtube.com/audiolibrary trong browser, user download thủ công; không scrape/download arbitrary media. Attribution required → lưu exact credit text, export `attribution.txt`. Không thay đổi tốc độ/pitch nhạc để né Content ID. Không coi music “royalty free” trên mạng hoặc AI generated là tự động được phép dùng.

Rights state: UNVERIFIED, APPROVED, REJECTED, EXPIRED; chỉ approved for intended use được mix. Approval là xác nhận của người dùng dựa trên bằng chứng, không phải xác minh pháp lý tự động. Evidence: source URL, track title/artist, license terms/copy or screenshot, date downloaded, asset SHA256, required credit, allowed platform/commercial use, expiration, user reviewer. Nếu file hash thay đổi thì approval invalid. Original sound effects/voice cũng phải quyền phù hợp; no_music export nếu không đủ evidence. Không có Content ID API local giả. Hiện checklist trước upload thủ công: quyền ảnh đầu vào, quyền output model, audio license/credit, AI disclosure khi áp dụng, review YouTube Studio checks. Không bảo đảm monetization/no copyright claim; video lặp lại/inauthentic có thể không đủ điều kiện. Không đăng video từ app trong MVP.

## 16. Import batch và file mẫu

CSV UTF-8 (có BOM được), header chính xác: `image,prompt,negative_prompt,mode,provider_id,aspect_ratio,preset,native_duration_ms,seed,export_preset`. Dòng có dấu phẩy/newline dùng standard CSV quoting. `image` tương đối dưới folder user chọn, không URL, không `..`/symlink escape; T2V để trống. Resolve import bằng root explicit, report row number + field error. Empty optional fields use visible batch defaults; prompt required; max 30 rows default. JSON array format tương đương; parse strict, reject duplicate fields if feasible. Image names trong examples chỉ minh họa, user tự cung cấp ảnh có quyền. Không coi sample file là queue thật. Variations seeds persist unique in batch when auto; explicit duplicate seed allowed only warning. Mỗi row có exact request hash; detect duplicate rows, hỏi confirm (người dùng có thể cố tình tạo lại). Không ngăn user tạo video giống nhau ngoài mục đích cảnh báo.

## 17. Output manifests và export

Mỗi clip export bundle có `final.mp4`, `manifest.json`, `prompt.txt` optional, `attribution.txt` nếu áp dụng. Có thể xuất MP4 riêng từ UI. Manifest versioned:
```json
{
  "schema_version": 1,
  "origin": "ai",
  "job_id": "<uuid>",
  "provider_id": "comfy.wan22.5b",
  "profile_revision": "<hash>",
  "model_revision": "<verified revision>",
  "input_sha256": "<sha256>",
  "prompt_original": "<user prompt>",
  "prompt_effective": "<submitted prompt>",
  "seed": 123,
  "native": {"width": 0, "height": 0, "duration_ms": 0, "fps": "<rational>"},
  "final": {"width": 0, "height": 0, "duration_ms": 0, "sha256": "<sha256>"},
  "audio": {"mode": "none", "asset_ids": [], "attribution": ""},
  "license_review": "<status>",
  "created_at": "<UTC timestamp>"
}
```
Zeros above placeholders only, never valid final manifest. JSON contains no token/cookie/absolute user path, default local; warn before sharing if prompt/private metadata included. Batch export naming `001_<job-shortid>.mp4`, deterministic order, sanitize filenames, no overwrite without confirmation, export report success/fail counts and per-job paths. Export copy by atomic temp, verify hash, handle cross filesystem/disk full. ZIP optional no original images unless user asks; no credentials.

## 18. Error taxonomy

| Code | UI action |
|---|---|
| INVALID_PROMPT / IMAGE_REQUIRED / IMAGE_INVALID | sửa input; no submit |
| UNSUPPORTED_SETTING | hiển thị supported options; no silent substitution |
| PROVIDER_UNREACHABLE | kiểm tra server URL/start engine |
| MODEL_MISSING / NODE_MISSING / WORKFLOW_INVALID | mở setup/profile diagnostics |
| HARDWARE_UNSUPPORTED / GPU_OOM / DISK_FULL | chọn compatible preset / giải phóng disk / đổi engine explicit |
| LICENSE_UNKNOWN / REMOTE_CONSENT_REQUIRED | review terms/consent |
| FREE_QUOTA_EXHAUSTED / COST_UNKNOWN / PAID_BLOCKED | hold/disable; không charge |
| RATE_LIMIT / NETWORK_TRANSIENT | retry only safe |
| SUBMISSION_UNKNOWN | reconcile; không submit lại tự động |
| GENERATION_FAILED / PROVIDER_OUTPUT_MISSING | show redacted diagnostics; retry if safe |
| MEDIA_INVALID / FFMPEG_NOT_FOUND / RENDER_FAILED | verify install/file, rerender raw if exists |
| AUDIO_RIGHTS_UNVERIFIED | choose no_music or review |
| CANCEL_UNSUPPORTED | explain active provider constraints |
| FILE_MISSING / HASH_MISMATCH | locate/reimport/recover |
| PERMISSION_DENIED / DB_LOCKED | actionable local error |

Log context: UTC, level, correlation job/attempt id, stage, code, elapsed, provider alias; no secrets, no full prompt by default, no personal EXIF. Traceback debug local opt-in; rotate logs e.g. 10 MB × 5. UI Copy diagnostics redacted. No fake progress/error messages. Error toast + persistent job error details. No exception swallowing.

## 19. Security, privacy và reliability

Single user desktop local. Bind app-managed services loopback, no public server. ComfyUI local endpoint may permit powerful workflow execution; only connect trusted engine. For remote: require explicit user-owned URL/HTTPS, consent, allowlisted origin, no redirects to other hosts, verify cert, no disabling TLS. Prevent SSRF by not letting prompt/CSV choose arbitrary URL; endpoint only settings and user confirmation. Avoid access to link-local/metadata services. Downloads only trusted provider endpoint, reject URL schemes/hosts not configured; byte and time caps. No untrusted arbitrary workflow execution; allowlisted verified class_type; no arbitrary custom node install, no eval/pickle from untrusted sources. Prefer official safetensors/checksums. Do not accept graph with partner/API nodes in local free-only mode. If official node has external dependency, review separately.

Secrets stored keyring, no .env plaintext secrets unless explicit dev override, .env.example placeholders, redact Authorization/cookies in logs. No analytics telemetry by default. Remote upload consent per provider, clear what image/prompt leaves device. Source files untrusted, validate extensions/magic/size, subprocess args safe, no path traversal or zip slip. User prompt is data passed to video model, not instructions to execute shell. No prompt-triggered downloads/plugins/network or commands. Confirm user has rights to reference images, prevent misuse via provider safety requirements, no bypass moderation. Do not silently upload or publish.

Resource limits: max 30 jobs per batch, disk threshold configurable e.g. 5 GiB free minimum for rendering (model download needs separate verified size), stream downloads default 1 GiB/job cap configurable, one GPU job default, timeouts. Graceful shutdown; preserve state; cache cleanup only when unreferenced. No retry storm. Local job data deletion requires confirmation; no deleting engine weights automatically.

## 20. Configuration và first-run

`.env.example` (non-secret):
```
FREE_ONLY=true
ALLOW_PAID=false
ALLOW_REMOTE_UPLOAD=false
COMFYUI_URL=http://127.0.0.1:8188
MAX_BATCH_SIZE=30
GPU_CONCURRENCY=1
MAX_IMAGE_MIB=25
MAX_IMAGE_PIXELS=40000000
MAX_DOWNLOAD_MIB=1024
DEFAULT_ASPECT_RATIO=9:16
DEFAULT_PRESET=draft
DEFAULT_EXPORT_PRESET=shorts1080
DEFAULT_AUDIO_MODE=none
```
Settings persisted in DB; CLI/dev overrides validated. Paid false hard-coded policy in MVP (not user togglable). First run opens setup: choose workspace, check tools, connect ComfyUI or skip, import official workflow, verify license and model status; skip means app still works library/compose/import, Generate disabled with useful setup link. Run without Internet after dependencies and local models installed. No mandatory signup or secret. App must offer help to run ComfyUI separately, not assume it's installed.

## 21. Documentation và distribution

README: product scope, screenshots of actual app only, install Windows/Linux, supported Python, dependency setup, run dev/build, link official model/engine instructions, how to add workflow profile, limitations hardware/time/quality/free cloud, no false guarantee. USER_GUIDE: first run, I2V, T2V, batch, import file, queue restart, export, audio rights. PROVIDERS: checked date/version/license/API routes, tested hardware and observed results, unsupported fields, quota evidence, setup steps. LICENSE_NOTICES: dependency notices + model license distinctions; check packaging obligations PySide/FFmpeg/ComfyUI before redistributing. Keep build artifacts out of git; OS-specific package generated on actual OS and smoke tested. PyInstaller bundle UI resources and migrations, no weights. No claim Windows build if only Linux tested. Include uninstall instructions (does not delete workspace by default).

## 22. Automated testing strategy

Unit tests use temp dir/SQLite, deterministic seeds, fake provider isolated in tests, mock HTTP responses fixture, no Internet/no paid API. Integration tests with real ffmpeg/ffprobe and generated synthetic test fixtures (mark preview/test), local mock HTTP server simulates ComfyUI protocol, assert request shape/binding; test real ComfyUI separately with env flag and actual installed graph/model, not CI default. UI tests pytest-qt headless/offscreen where supported. GPU end-to-end run opt-in, record hardware/runtime/model and actual output duration. Tests must skip with reason if dependency missing, not report skipped as passed. Include tests below as IDs in implementation status.

## 23. Acceptance cases (minimum)

| ID | Scenario | Expected |
|---|---|---|
| T01 | First run no ComfyUI | App opens, Generate disabled, setup actionable |
| T02 | Valid PNG/JPG/WebP | Correct thumbnail, hash, dimensions, local copy |
| T03 | Corrupt/huge/animated/unsafe path image | Reject with typed error |
| T04 | EXIF rotation/transparency | Correct RGB normalized preview, no metadata leak |
| T05 | Vietnamese multiline prompt | Preserved through DB/JSON/workflow |
| T06 | I2V missing image | No provider request |
| T07 | Empty prompt | No provider request |
| T08 | T2V unsupported | Disabled / reject |
| T09 | Unsupported duration or negative prompt | Reject, options shown |
| T10 | Paid or price unknown provider | Block before submit |
| T11 | Remote consent false | No upload |
| T12 | Free quota exhausted | No charge, hold job |
| T13 | Auto selects healthy compatible local profile | Deterministic, reason saved |
| T14 | No eligible provider | No fake output, guidance |
| T15 | Batch variants N=10 | 10 durable jobs, unique auto seeds |
| T16 | Multi-image batch | Correct input/prompt per row/order |
| T17 | CSV valid Unicode/quoted fields | Parsed correctly |
| T18 | CSV traversal, bad seed/mode, over limit | Row-specific errors, no accidental enqueue |
| T19 | Double-click Generate | Single job per idempotency key |
| T20 | Multiple workers race | One claim only |
| T21 | Missing node/model/profile hash | Preflight fails before submit |
| T22 | Graph binding Unicode and quote | Only bound inputs modified; graph valid |
| T23 | Partner/cloud node in local workflow | Block free-only |
| T24 | Successful mock ComfyUI lifecycle | Upload → prompt → history → view, typed output |
| T25 | HTTP 400 node_errors | Actionable failure; no retry storm |
| T26 | Poll transient network failure | Safe retry/backoff, no new submit |
| T27 | POST timeout ambiguous | RECONCILE_REQUIRED, no duplicate job |
| T28 | Restart after external_id persisted | Resume status by ID |
| T29 | Restart after raw downloaded | Resume FFmpeg, no re-generation |
| T30 | Cancel queued | Cancelled, no request |
| T31 | Shared engine active external job | No global interrupt |
| T32 | Pause batch | Stops new claims, active continues |
| T33 | One failed batch row | Remaining independent jobs run |
| T34 | Disk full or corrupted download | No SUCCEEDED, cleanup partial safely |
| T35 | FFmpeg real normalization 9:16 | Valid MP4 1080x1920, ratio, no distortion |
| T36 | Three clips compose reorder/trim | Correct order and duration tolerance |
| T37 | Audio unverified | Block mixing, silent option |
| T38 | Approved track + attribution | Mix correct duration, attribution file |
| T39 | Generated raw unknown audio | Strip by default, no_music truly no source music |
| T40 | Output missing or hash changed | Not listed as healthy valid file |
| T41 | Export collision/cross-filesystem | Confirm, preserve original, verified copy |
| T42 | DB migration/backup restore | Jobs/assets preserved |
| T43 | API secrets in error response | Redacted log and diagnostics |
| T44 | UI remains responsive during mock/FFmpeg | Actions and progress work |
| T45 | Real Wan I2V on supported hardware | Actual AI motion MP4 from prompt + image, model provenance |
| T46 | Real T2V supported profile | Actual video, no fabricated source image |
| T47 | Real batch of 3 clips | 3 valid independent MP4 outputs, no duplicates submissions |
| T48 | UI restart and library reuse | Correct request loaded, seed policy visible |
| T49 | License unknown weights | Production export gate, clear status |
| T50 | Crash after final rename before DB commit | Reconcile file via manifest, no duplicate rendering |

For media tests use generated colored clips with distinct motion/order markers and verify via extracted frames/timestamps; not claim AI from these fixtures. Real smoke test T45 required for claiming real AI integration complete; record whether T46/T47 executed. No hard-coded passing output.

## 24. Milestones, execution order và Definition of Done

**M0 Foundation:** repo structure, pinned env, desktop shell, SQLite migrations, settings, first-run environment check, README startup. Actual app opens; no fake Generate. Tests config/storage.

**M1 Input & library:** upload/preview/image normalization, prompt/settings form, DTO validation, manual clip import and library. Tests T02–T09, T40. Buttons have real actions.

**M2 Persistent queue + media:** scheduler, attempts/state/event recovery, fake provider in tests only, real FFmpeg normalize/compose/export, batch modes, error/cancel/retry. UI runnable without AI for imported clips. Tests T15–T20, T26–T36, T40–T44/T50. App labels synthetic preview separately if developer includes a demo.

**M3 REAL AI MVP (priority immediately after M2):** ComfyUI adapter, official Wan2.2 5B API workflow import/bindings, preflight, local free policy, upload/prompt/history/view, download verify, actual generation. T21–T29 + T45 with installed GPU/model. If unavailable, record M3 BLOCKED_REAL_ENGINE, keep mock contract tests passing and give exact setup steps; do not claim done. User's main goal is not fulfilled until T45 passes. Do not postpone real adapter indefinitely while polishing UI.

**M4 More AI:** integrate validated Wan14B and/or LTX workflows where hardware/license allows, T2V, router, benchmark, real batch. Optional official cloud free adapter only if proven hard cap; can omit entirely and report no verified free API. T10–T14, T46–T47. Do not create meaningless "Kling Free" buttons.

**M5 Audio + polish:** music import/review/attribution/no_music, UX localization, previews, presets, accessibility, backup, app package. T37–T39/T42/T48/T49. No YouTube publishing. Verify supported OS builds, actual test results.

Definition of Done: code exists in repo; app can launch; real operations tested; no unhandled crashes in covered cases; outputs ffprobe/decode verified; local no API fee by architecture; provider free claim supported; no secret leaks; status file lists all test IDs with pass/fail/skip and command, date, OS, versions, observed evidence; README has exact run instructions and blockers. Build report distinguishes ready vs not tested on each OS. Acceptance for product: user can select a local image, type prompt, click Generate, and get actual AI-generated video MP4 on a supported configured engine; batch and compose work with actual output. If hardware insufficient, distinguish implemented vs verified, not promise generation. Do not stop with only architecture or plan.

## 25. Official references for implementation (checked 2026-12-09)

- ComfyUI repository: https://github.com/Comfy-Org/ComfyUI — install/runtime/license.
- ComfyUI server HTTP/WS: https://docs.comfy.org/development/comfyui-server/comms_routes — route lifecycle; verify actual server version and output node schema.
- Wan2.2 ComfyUI workflow: https://docs.comfy.org/tutorials/video/wan/wan2_2 — official 5B and 14B templates, model files, offload notes.
- Wan2.2 repo: https://github.com/Wan-Video/Wan2.2 — CLI examples and model license/hardware notes.
- Wan weights: https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B — verify model card/revision and license.
- LTX ComfyUI integration: https://github.com/Lightricks/ComfyUI-LTXVideo — verify particular workflow/version/weights.
- LTX official docs: https://docs.ltx.io/open-source-model/getting-started/quick-start/ — current model paths may change.
- Hugging Face Inference Providers pricing: https://huggingface.co/docs/inference-providers/main/pricing — main docs at check show no included credits for Free users; don't infer free API.
- YouTube Audio Library: https://support.google.com/youtube/answer/3376882 — official safe audio, attribution and monetization conditions.
- FFmpeg official docs: https://ffmpeg.org/documentation.html — validate commands against installed build.
- Qt for Python: https://doc.qt.io/qtforpython-6/ — verify current APIs, install and licensing.

References are not evidence that integrations were executed. This is a design specification, not an implemented app, not bundled model weights, not actual AI video generation. Coding agent must verify again before using changing provider versions or APIs. No guarantee of free online inference, performance, commercial rights for every model or YouTube monetization.
