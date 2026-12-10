# Implementation status

Cập nhật: **2026-12-10** (UI redesign V4 đang triển khai). Mọi kết quả dưới đây là kết quả chạy thực tế trên máy này;
không có dòng nào được đánh dấu pass dựa trên video giả hay tuyên bố suông.

## UX/UI redesign V4 — hoàn tất UI shell (2026-12-10)

- **Đã làm:** redesign V4 UI shell (activity bar 10 mục, tab workspace 15 trang lazy-loaded, inspector dock, bottom panel, status bar, command palette Ctrl+Shift+P); design tokens VS Code Dark (`#1E1E1E`) + light + system theme; trang Voice dùng VoiceboxService tập trung (install/repair/start/stop/lifecycle UI); `_activate_activity`/`_open_tab`/`_on_tab_changed` gọi đúng `on_hidden()`/`on_shown()` khi chuyển tab (timer hàng đợi dừng khi rời trang).
- **Đã làm:** hệ thống thông báo toàn cục (toast) — `NotificationManager` với `ToastWidget`, hiển thị tại góc dưới phải, auto-dismiss qua `QTimer`, mức info/success/warning/error; MainWindow có method `notify()`; pages có thể gọi `self.window().notify(...)`.
- **Đã làm:** wizard hướng dẫn lần đầu chạy (onboarding) — `OnboardingWizard` QDialog hiện khi chưa từng onboard, các bước: Chào mừng → Thư mục làm việc → Giao diện → Voicebox (tùy chọn) → Kiểm tra FFmpeg → Hoàn tất; lưu `onboarded=1`, `theme`, `voicebox_auto_start` vào DB; có thể bỏ qua.
- **Đã làm:** tối ưu hiệu năng — pages tạo lazy qua `_LazyPagesDict` (chỉ tạo widget khi truy cập lần đầu, không tạo cả 15 trang khi khởi động); `CreatePage._mode_changed` debounce 80ms tránh gọi `reload()` lặp lại khi chuyển chế độ nhanh; `CreatePage.tasks_enqueued` kích hoạt toast thông báo.
- **Đã kiểm tra:** toàn bộ unit suite (`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q`) **PASS 162/162**; `tests/unit/test_ui_smoke.py` đã cập nhật cho API mới (lazy pages, activity bar, tab keys, màu theme `#1E1E1E`); compile UI OK.
- **Lint:** chưa chạy được Ruff vì executable/module không có trong PATH hoặc `.venv`; không cài thêm dependency trong milestone này.
- **Còn lại:** kiểm tra trực quan trên desktop thật và ảnh chụp UI; không tuyên bố redesign V4 hoàn tất đến mức sản xuất.
- Tài liệu nền: `docs/UI_DESIGN_SYSTEM_V4.md`, `docs/UX_GUIDELINES_V4.md`.

## ComfyUI khởi chạy với PyTorch CPU-only — 2026-12-10

- **Dữ kiện:** ComfyUI venv có `torch 2.15.0+cpu`, `torch.version.cuda=None`,
  `torch.cuda.is_available()=False`; lệnh không có `--cpu` gọi `torch.cuda.current_device()` và thoát
  với `AssertionError: Torch not compiled with CUDA enabled`. Bản ComfyUI này hỗ trợ cờ `--cpu`.
- **Đã sửa:** trang AI Models chuyển các cờ từ lệnh cấu hình vào process (không gọi shell); khi thấy
  lỗi CUDA này trong lúc startup, tự thêm `--cpu` và thử lại tối đa một lần. Lệnh copy cũng giữ cờ.
- **Đã kiểm tra:** unit test parser/UI và toàn bộ unit suite pass; ComfyUI chạy trực tiếp với `--cpu` trả JSON tại
  `/system_stats` (keys `devices`, `system`) và tiến trình test đã dừng.
- **Shutdown:** khi đóng cửa sổ chính, worker dừng và process ComfyUI do app tạo được terminate/kill;
  test dùng process con giả xác nhận process đã thoát. Cờ shutdown cũng chặn CPU fallback khởi động lại.
- **Giới hạn kiểm chứng:** harness Qt standalone với ComfyUI thật bị segmentation fault khi đóng;
  tiến trình thử nghiệm còn lại đã được dừng bằng PID cụ thể. Không ghi nhận đây là app-managed
  end-to-end pass. Chưa xác minh workflow/model hay sinh video AI thật.

## Crash khi ComfyUI báo sẵn sàng — 2026-12-10

- **Nguyên nhân xác nhận trong source:** callback `_on_comfy_ready()` gọi `self.reload()` trên
  `ProvidersPage`, nhưng trang không có method đó. Lỗi phát sinh đúng sau khi process quản lý app
  nhận `/system_stats` thành công; không có coredump/journal crash record để xác định sâu hơn hành
  vi thoát của Qt.
- **Đã sửa:** callback nạp lại provider registry bằng `services.reload_engine(status.url)`, làm mới
  bảng profile, và bắt/lưu lỗi để không cho exception thoát khỏi Qt signal.
- **Kiểm thử:** phát trực tiếp signal `ready_changed` với trạng thái thành công và lỗi reload;
  toàn bộ unit suite PASS. Tiến trình ComfyUI còn mồ côi ở PID 1573 đã được dừng; cổng 8188 hiện
  không còn listener.

## Môi trường quan sát được

| Mục | Giá trị |
|---|---|
| OS | Linux 6.19.10-300.fc44.x86_64 (Fedora 44) |
| Python | 3.12.16 (`.venv`), đúng dải đặc tả 3.11/3.12 |
| GUI | PySide6 6.12.1 (Qt 6) |
| DB | SQLite (WAL, FK ON), SQLAlchemy 2.0.59, Alembic 1.20.1 |
| Khác | Pydantic 2.14.4, HTTPX 0.29.0, Pillow 12.3.0, pytest 9.2.0, pytest-qt 4.5.0 |
| FFmpeg | 8.1.4 (`/usr/bin/ffmpeg`, `/usr/bin/ffprobe`) |
| GPU | **Không phát hiện GPU NVIDIA** (`nvidia-smi` không có) |
| RAM | ~15 GiB |
| ComfyUI | **Không chạy** (không có cổng 8188); không có model/workflow thật |
| VieNeu runtime | **Chưa cài** |

## Lệnh đã chạy và kết quả

| Lệnh | Kết quả |
|---|---|
| `scripts/dev_setup.sh` (Python 3.12.16) | PASS (PySide6, SQLAlchemy, Alembic, Pydantic, HTTPX, Pillow, pytest, pytest-qt, keyring, jsonschema) |
| `.venv/bin/alembic revision --autogenerate` + `alembic upgrade head` | PASS – 21 bảng (gồm tasks/task_deps/task_attempts/task_outputs, projects/scenes, voice_*, handoffs, export_records) |
| `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/unit -q` | **PASS – 162 test** |
| `.venv/bin/ruff check src tests scripts --select F,E9` | PASS – “All checks passed!” |
| `QT_QPA_PLATFORM=offscreen FREE_VIDEO_STUDIO_WORKSPACE=/tmp/opencode/app_smoke timeout 8 .venv/bin/python -m free_video_studio` | PASS – app khởi động, tạo workspace/migration/worker, event loop chạy (thoát do timeout chủ động) |
| `python scripts/check_environment.py` | FFmpeg/ffprobe OK; ComfyUI unreachable, không GPU; `can_generate_ai=false` |
| `QT_QPA_PLATFORM=offscreen FREE_VIDEO_STUDIO_WORKSPACE=<tmp> timeout 8 ./run.sh` | PASS – launcher mở app tới event loop; dừng chủ động sau 8 giây |
| `jsonschema.validate(project_v3.example + assets.background_image, project_v3.schema)` | PASS |

## Milestones (V3 §11)

| Milestone | Trạng thái | Bằng chứng / giới hạn |
|---|---|---|
| M0 Foundation | **PASS** | Repo, config FREE_ONLY bất biến, domain contracts, SQLite + Alembic, workspace an toàn, logging redaction, PySide6 shell 13 trang với Tổng quan, form tạo theo bước, thumbnail ảnh tham chiếu và hàng đợi dễ theo dõi. Test: `test_config`, `test_storage`, `test_db`, `test_hardware`, `test_ui_smoke`. |
| M1 Core UI/input/FFmpeg | **PASS** | Import ảnh/video/audio thật, normalize/trim/concat/mux/QA, library + compose UI. Test: `test_images`, `test_assets`, `test_ffmpeg`, `test_assembly`. |
| M2 Queue & DAG | **PASS** | Task DAG bền vững, claim CAS, idempotency, retry/cancel/recovery, batch CSV/JSON, project revision + invalidation chọn lọc, export bundle. Test: `test_dag`, `test_queue`, `test_worker`, `test_batch`, `test_project_service`, `test_export_pipeline`. |
| M3 Real video MVP | **PARTIAL – BLOCKED_REAL_ENGINE** | Adapter ComfyUI + workflow registry + mock HTTP lifecycle PASS (`test_comfyui`). Không có ComfyUI/GPU/model thật → T45/V301/V302 chưa nghiệm thu thật. |
| M4 Image & auto_i2v | **PARTIAL – BLOCKED_REAL_ENGINE** | Tạo nhanh mặc định AUTO I2V; ảnh nhân vật/bối cảnh tách riêng, tùy chọn; khi không nhập prompt ảnh thì dùng prompt cảnh. Registry chặn AUTO I2V nếu thiếu profile T2I. DAG IMAGE_GEN → VIDEO_GEN + image provider test với fake PASS. Chưa có ComfyUI/profile/model thật. |
| M5 Voice | **PARTIAL – BLOCKED_REAL_ENGINE** | Consent/clone/duyệt/thu hồi, subtitle SRT, narration mix, VieNeu adapter JSONL (test bằng fake worker) PASS. Chưa có SDK/model VieNeu thật; chất lượng giọng cần nghe thủ công. |
| M6 Video controls | **PARTIAL – BLOCKED_REAL_ENGINE** | Mode contracts (V2V/motion/reference/first-last/extend) + Flow handoff PASS. Chưa có VACE/LTX workflow thật; các mode không có profile bị từ chối rõ ràng. |
| M7 Batch all-in-one | **PARTIAL – BLOCKED_REAL_ENGINE** | Batch + full project DAG export bundle PASS với fake video provider. Chưa chạy dự án hỗn hợp thật (thiếu engine). |
| M8 Hardening/packaging | **PARTIAL** | README, PROVIDERS, USER_GUIDE, LICENSE_NOTICES, lint, status đầy đủ; `scripts/build.sh` (PyInstaller onedir) đã có nhưng **chưa chạy/smoke test** trên máy này (V335 NOT_TESTED). |

## Baseline acceptance T01–T50

Chú thích: PASS = test thật offline/mock hợp lệ; PARTIAL = một phần hành vi; BLOCKED_REAL_ENGINE = cần AI engine thật; NOT_IMPLEMENTED = chưa có code.

| ID | Kết quả | Bằng chứng / giới hạn |
|---|---|---|
| T01 | PASS | `test_ui_smoke`: app mở không engine, nút Generate bị tắt kèm lý do. |
| T02 | PASS | `test_images` PNG/JPG/WebP; `test_assets` lưu bản normalized + hash. |
| T03 | PASS | `test_images` corrupt/huge/animated; `test_storage` traversal/symlink. |
| T04 | PASS | `test_images` EXIF rotation + transparency flatten, metadata strip. |
| T05 | PASS | `test_contracts` prompt tiếng Việt nhiều dòng qua JSON roundtrip. |
| T06 | PASS | `test_contracts` i2v thiếu ảnh bị reject trước khi có task. |
| T07 | PASS | `test_contracts` prompt rỗng/whitespace bị reject. |
| T08 | PASS | `test_dag` mode không có engine bị từ chối. |
| T09 | PASS | `test_comfyui` duration không hỗ trợ → `UNSUPPORTED_SETTING`, không tự đổi; negative chỉ khi binding có. |
| T10 | PASS | `test_policies` paid/unknown bị chặn; `test_router` không chọn paid. |
| T11 | PASS | `test_policies` remote transfer cần consent. |
| T12 | NOT_VERIFIED | Không có provider quota thật để test hết hạn mức. Code giữ task khi lỗi rate-limit. |
| T13 | PASS | `test_router` chọn deterministic theo provider id + mode. |
| T14 | PASS | `test_router`/`test_worker` `NO_VIDEO_ENGINE`, không tạo output giả. |
| T15 | PARTIAL | Batch nhiều dòng độc lập đã test; “variations N=10” qua UI chưa test riêng. |
| T16 | PASS | `test_batch` mỗi dòng giữ đúng ảnh/prompt riêng. |
| T17 | PASS | `test_batch` CSV Unicode có dấu ngoặc kép. |
| T18 | PASS | `test_batch` traversal, mode sai, thiếu cột, quá 30 dòng. |
| T19 | PASS | `test_queue` enqueue trùng request khi task còn chạy trả cùng task id. |
| T20 | PASS | `test_queue` 5 thread claim đồng thời → 5 task khác nhau, không trùng. |
| T21 | PASS | `test_comfyui` hash sai, node chưa khai báo, thiếu model/license bị chặn trước submit. |
| T22 | PASS | `test_comfyui` chỉ input được bind thay đổi; Unicode + quote giữ nguyên; graph gốc không đổi. |
| T23 | PASS | `test_comfyui` node `KlingAPINode` bị `PAID_BLOCKED`. |
| T24 | PASS | `test_comfyui` mock upload → prompt → history → view, output typed. |
| T25 | PASS | `test_comfyui` HTTP 400 node_errors → `WORKFLOW_INVALID`, chỉ 1 POST. |
| T26 | PARTIAL | Có backoff 1.5× tới poll_max và retryable error; chưa có test transient GET riêng. |
| T27 | PASS | `test_comfyui` POST timeout → `SUBMISSION_UNKNOWN`; `test_worker` → `RECONCILE_REQUIRED`, không submit lại. |
| T28 | PARTIAL | Restart sau external_id → `RECONCILE_REQUIRED` (an toàn); tự resume theo history chưa implement. |
| T29 | NOT_IMPLEMENTED | Chưa resume postprocess khi raw đã tải xong sau crash. |
| T30 | PASS | `test_queue` cancel task queued → CANCELLED, cascade descendants. |
| T31 | PASS | `test_comfyui` cancel running trả False, `interrupt` không gọi. |
| T32 | NOT_IMPLEMENTED | Có cột `paused` ở batches nhưng chưa nối vào dispatch/UI. |
| T33 | PASS | `test_queue` một task fail chặn descendant nhưng task độc lập vẫn QUEUED. |
| T34 | PARTIAL | Download cap + xóa `.part` khi lỗi PASS; disk-full chưa mô phỏng. |
| T35 | PASS | `test_ffmpeg` normalize ra đúng 360x640 (9:16), H.264/yuv420p. |
| T36 | PASS | `test_ffmpeg` + `test_assembly` 3 clip reorder/trim, kiểm tra màu frame và duration. |
| T37 | PASS | `test_assembly` nhạc chưa duyệt → `AUDIO_RIGHTS_UNVERIFIED`. |
| T38 | PARTIAL | Mix nhạc đã duyệt PASS; attribution audio chưa nối vào `credits.txt`. |
| T39 | PASS | `test_ffmpeg` `normalize_video` bỏ audio nguồn mặc định. |
| T40 | PASS | `test_assets` asset mất file → `FILE_MISSING`, không coi health. |
| T41 | PARTIAL | Export tạo thư mục unique, atomic copy; cross-filesystem/disk-full chưa test. |
| T42 | PARTIAL | Migration PASS; backup/restore SQLite chưa implement. |
| T43 | PASS | `test_security` redact Bearer/key/token/cookie lồng nhau. |
| T44 | PARTIAL | IO nặng chạy worker thread; UI offscreen smoke PASS; chưa đo responsiveness thực. |
| T45 | BLOCKED_REAL_ENGINE | Không có GPU/ComfyUI/Wan model. Không claim đã chạy. |
| T46 | BLOCKED_REAL_ENGINE | Như trên. |
| T47 | BLOCKED_REAL_ENGINE | Như trên. |
| T48 | PARTIAL | Request/seed lưu DB; reuse qua UI chưa e2e test. |
| T49 | PASS | `test_comfyui` license unknown → `MODEL_LICENSE_UNVERIFIED`. |
| T50 | PARTIAL | Startup recovery không resubmit; reconcile dựa manifest chưa implement. |

## V3 acceptance V301–V340

| ID | Kết quả | Bằng chứng / giới hạn |
|---|---|---|
| V301 | BLOCKED_REAL_ENGINE | Pipeline prompt-only với fake provider PASS (`test_worker::test_full_prompt_only_pipeline`); chưa có AI clip thật. |
| V302 | BLOCKED_REAL_ENGINE | DAG IMAGE_GEN→VIDEO_GEN PASS (`test_dag`), image fake PASS (`test_worker`); chưa có engine thật. |
| V303 | PASS | `test_contracts`: T2V không cần ảnh; I2V bắt buộc ảnh. |
| V304 | BLOCKED_REAL_ENGINE | Fake image provider PASS; cần ComfyUI FLUX/SDXL thật. |
| V305 | PASS | `test_contracts` role không tương thích bị reject trước submit. |
| V306 | BLOCKED_REAL_ENGINE | Contract/plan V2V có test; chưa có workflow thật. |
| V307 | BLOCKED_REAL_ENGINE | Contract subject/motion bắt buộc cả hai; chưa có graph thật. |
| V308 | BLOCKED_REAL_ENGINE | Contract first-last bắt buộc start+end; chưa có graph thật. |
| V309 | BLOCKED_REAL_ENGINE | Mode extend có contract; chưa có profile native. |
| V310 | PASS | `test_handoff`: package prompt/media/manifest, URL chính thức, WAITING_EXTERNAL bền vững, import có ffprobe/hash, provenance external_manual + provider claim user-declared. |
| V311 | PASS | Không có code tự động gọi Flow/đọc cookie; manifest ghi credit unknown do người dùng kiểm tra. |
| V312 | PASS | Không có adapter official API nào; policy FREE_ONLY chặn trước mạng (`test_policies`). Không tồn tại đường gọi. |
| V313 | BLOCKED_REAL_ENGINE | Adapter contract PASS (`test_vieneu` với fake worker); chưa có VieNeu/model thật, chưa nghe thử. |
| V314 | PASS | `test_voice_consent` clone thiếu consent bị chặn, không synth. |
| V315 | BLOCKED_REAL_ENGINE | Consent → profile chờ duyệt → duyệt PASS với fake speech; cần SDK thật để có WAV thật. |
| V316 | PASS | `test_voice_consent` thu hồi consent → task TTS queued CANCELLED, profile revoked, synth bị chặn. |
| V317 | PASS | `test_voice_consent` mẫu 0.3s → `VOICE_SAMPLE_INVALID`, không tự chọn giọng mặc định. |
| V318 | PASS | `test_assembly` giọng dài hơn clip → `SPEECH_TOO_LONG`; không cắt lời. |
| V319 | PASS | `test_subtitles` thứ tự, không chồng lấn, end ≤ duration, Unicode roundtrip. |
| V320 | PARTIAL | `no_music.mp4` được tạo khi mix nhạc; rights gate PASS. Chưa có test riêng “invalid track excluded, narration retained”. |
| V321 | PASS | `test_ffmpeg` audio nguồn bị strip mặc định. |
| V322 | BLOCKED_REAL_ENGINE | Chưa có engine thật cho dự án hỗn hợp; các mảnh với fake đã test. |
| V323 | PASS | `test_queue` task fail không dừng task độc lập; descendant bị BLOCKED. |
| V324 | NOT_IMPLEMENTED | Chưa reuse ảnh đã sinh sau crash (reconcile nâng cao). |
| V325 | PASS | `test_queue` recovery → RECONCILE_REQUIRED; `test_worker` timeout → không duplicate POST. |
| V326 | PASS | `test_project_service` sửa cảnh 0: task cảnh 0 + compose/qa/export bị hủy; task cảnh 1 giữ nguyên. |
| V327 | PASS | `test_dag`/`test_queue` cycle bị reject trong transaction. |
| V328 | PARTIAL | Batch 2 dòng + giới hạn 30 PASS; chưa có test 30 mock với cancel/retry đầy đủ. |
| V329 | PASS | `test_policies`/`test_router`: free cap chưa chứng minh → không chọn, không fallback paid. |
| V330 | PASS | Không GPU: cảnh báo rõ trong environment; import/compose test vẫn chạy thật. |
| V331 | PARTIAL | Manifest không chứa mẫu giọng/embedding/transcript/secret; chưa có test bundle voice đầy đủ với consent ID. |
| V332 | PASS | `test_storage` traversal/symlink; `test_comfyui` binding link và URL metadata bị chặn. |
| V333 | PASS | `test_ffmpeg` output đúng kích thước yêu cầu; manifest lưu native vs final riêng. |
| V334 | PASS | `test_comfyui` profile tắt/license unknown bị disable với lý do. |
| V335 | NOT_TESTED | Chưa build/package PyInstaller trên máy này. |
| V336 | PASS | `test_dag` T2V prompt-only không sinh image task, không cần LLM. |
| V337 | PASS | `test_handoff` import ảnh thay video bị `FLOW_IMPORT_INVALID`; media hỏng bị ffprobe reject. |
| V338 | PARTIAL | Một worker tuần tự bảo đảm không chạy song song GPU/CPU; chưa có lock đa tài nguyên/test concurrent TTS UI. |
| V339 | NOT_IMPLEMENTED | Chưa có partial project export theo lựa chọn người dùng. |
| V340 | BLOCKED_REAL_ENGINE | Không thể có MP4 AI thật + giọng Việt thật trên máy không engine. Không claim pass. |

## Lỗi thật đã gặp và cách sửa trong phiên này

| Lỗi | Nguyên nhân | Cách sửa |
|---|---|---|
| `ModuleNotFoundError: infrastructure.domain` | import tương đối thiếu một cấp trong `infrastructure/*` | đổi `..domain` → `...domain` |
| `AmbiguousForeignKeysError` ở `Asset.rights` | 2 FK từ asset_rights → assets | khai báo `foreign_keys` rõ ràng |
| UI test crash “Signal source has been deleted” | Worker Qt bị GC khi cửa sổ đóng | giữ registry tham chiếu tới khi `run()` xong |
| Callback sau khi widget bị hủy | worker hoàn tất sau teardown | `safe_callback` dùng `shiboken6.isValid` |
| `Session.exec_driver_sql` không tồn tại | API test sai | dùng `session.connection().exec_driver_sql` |
| `can't compare offset-naive and offset-aware` | SQLite DateTime mất tz | chuẩn hóa UTC aware khi so sánh recovery |
| `STATE_CONFLICT` khi chạy image/TTS/prep | thiếu transition `PREPARING→GENERATING/POSTPROCESSING`, `GENERATING→POSTPROCESSING` | bổ sung transition hợp lệ |
| CSV đọc ra header thành dữ liệu | `zip(fields, values)` với `values` là dict | dùng `list(DictReader)` trực tiếp |
| Narration mất sau concat | `concat_videos` strip audio | tạo narration track theo thời lượng clip thật rồi mux một lần |
| Handoff không tìm thấy asset | Asset UUID hex không gạch nối vs contract chuẩn hóa UUID | thống nhất `str(uuid.uuid4())` |
| Import ảnh vào Flow “thành công” | ffprobe coi PNG là video stream | kiểm tra format image + bắt lỗi probe → `FLOW_IMPORT_INVALID` |
| Tự đổi duration khi không hỗ trợ | worker fallback im lặng | reject `UNSUPPORTED_SETTING` với danh sách hợp lệ |

## Blocker và bước tiếp theo

1. **Real AI engine** (blocker chính): cần ComfyUI + GPU + model hợp lệ. Khi có, import workflow Wan2.2 TI2V 5B API-format, điền `profile.json` thật, chạy T45/V301/V302/V340 và ghi hash/ffprobe thật.
2. VieNeu runtime thật để có V313/V315 và nghe thử thủ công.
3. VACE/LTX profiles cho V2V/motion/first-last/extend (M6).
4. Resume/reconcile nâng cao sau crash (T28/T29/T50), batch pause (T32), partial export (V339).
5. PyInstaller onedir + bundle migrations/resources: `scripts/build.sh` đã chuẩn bị; chưa chạy nên V335 vẫn `NOT_TESTED`.
6. Backup/restore SQLite (T42) và đo responsiveness (T44).
