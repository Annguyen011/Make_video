# FREE AI VIDEO STUDIO V3.0 — ALL-IN-ONE

Ngày 09/12/2026 | Đặc tả thực thi dành cho AI Coding Agent | Windows/Linux desktop | UI tiếng Việt

## 0. Quy tắc ưu tiên và phạm vi

Tài liệu này là đặc tả bắt buộc mới. `02_CORE_BASELINE.md` là baseline V2 đã thiết kế, được giữ để tái sử dụng các chi tiết SQLite, queue, FFmpeg, security, ComfyUI, UI và tests. **V3 thắng mọi mâu thuẫn** về modes, phạm vi sản phẩm, data contracts, queue dependencies, milestones, router, màn hình và nghiệm thu. Không triển khai hai app. Thêm migration tương thích V2; không xóa dữ liệu. Các ID T01–T50 của baseline giữ ý nghĩa ở phần còn áp dụng; dùng V3 tests bổ sung. File examples V2 là minh họa legacy, không phải profile chạy được. `project_v3.example.json` là ví dụ input mới; schema kiểm tra cấu trúc, còn kiểm tra cross-field và license tại runtime.

Mục tiêu: người dùng chỉ cần prompt, có thể thêm ảnh/video/giọng mẫu hoặc không; ứng dụng tạo tài sản thiếu, video chuyển động AI thật, giọng đọc Việt, nhạc hợp lệ, phụ đề tùy chọn và MP4 hoàn chỉnh. Tạo một clip, nhiều biến thể, hoặc dự án nhiều cảnh. Không phải app nghiên cứu trend, không tự đăng YouTube, không phải chatbot. Hỗ trợ prompt độc lập, kịch bản do user cung cấp, tách cảnh tự động tùy chọn. AI planner chỉ phục vụ prompt đã có, không nghiên cứu chủ đề thay user.

FREE_ONLY mặc định và ở V3 là hard constraint: không phát sinh API fee, không dùng trial tự chuyển paid, không yêu cầu thẻ, không vượt quota. Local có chi phí điện/phần cứng. Cloud chỉ tự động nếu API chính thức và hard free cap được xác minh trên tài khoản; không chứng minh được thì disabled. Manual Flow có thể miễn phí theo tài khoản nhưng user tự kiểm tra credit và thao tác. Không giả lập output AI. Không bypass, reverse-engineer, cookie, CAPTCHA, scrape endpoint riêng. Không auto download weights lớn/cài driver/custom node hoặc upload dữ liệu ra ngoài nếu chưa có quyền. Không nhúng model/GPU dependencies vào GUI process. Không clone giọng người khác nếu không có sự đồng ý rõ ràng; cấm tính năng mạo danh lừa đảo, không có thư viện giọng người nổi tiếng. Không auto publish. Không cam kết tất cả provider hoặc máy yếu hoạt động.

## 1. User stories và mode semantics

| Mode | Input bắt buộc | Input tùy chọn | Output |
|---|---|---|---|
| t2i | prompt | negative, seed, aspect | image |
| t2v | prompt | negative, seed | video |
| i2v | prompt, start_image | end image nếu hỗ trợ | video |
| auto_i2v | prompt | image_prompt, motion_prompt | image rồi video |
| v2v | prompt, source_video | strength, mask | video |
| motion_transfer | prompt, subject_image, motion_video | control_type, strength | video |
| reference_to_video | prompt, reference_images | start/end nếu profile hỗ trợ | video |
| first_last | prompt, start_image, end_image | negative | video |
| extend | prompt, source_video | additional duration | continuation hoặc extended video theo profile |
| tts | narration_text, preset voice | rate nếu hỗ trợ | audio |
| clone_tts | narration_text, consented_voice_profile | language, style nếu hỗ trợ | audio |
| auto_video | prompt/kịch bản | scene list, assets, voice, music | final MP4 |
| compose | ordered clips | voice/audio/subtitle | final MP4 (không phải AI generation) |

Motion transfer = lấy chuyển động/pose/depth/edge từ video tham chiếu, tạo video mới với ảnh chủ thể nếu workflow hỗ trợ cả hai; không phải copy pixel hoặc bảo đảm chuyển động y hệt. V2V = biến đổi nội dung video đầu vào. Extend = sinh thêm chuyển động thật, không loop, duplicate frame hoặc slow motion giả. Last-frame I2V fallback chỉ được user chọn, ghi rõ `continuation_from_last_frame`, không gọi native extension. First-last không dùng ảnh thứ hai làm reference tùy tiện. Reference-to-video không thay bằng mỗi ảnh một clip trừ khi user chọn batch khác. Không có profile đã kiểm chứng cho mode thì disabled hoặc manual handoff, không coi là hoàn thành.

T2V route trực tiếp nếu model hỗ trợ. Trang Tạo nhanh mặc định AUTO_I2V; người dùng có thể chọn T2V trực tiếp nếu workflow hỗ trợ. Auto_I2V sinh ảnh bằng engine image rồi dùng đúng asset output làm start_image; nếu image_prompt trống thì dùng prompt cảnh. T2V và Auto_I2V có thể nhận riêng `subject_image` (nhân vật) và `background_image` (bối cảnh), cả hai đều tùy chọn. Chỉ gửi ảnh tham chiếu khi profile video khai báo binding tương ứng; nếu không, báo lỗi rõ ràng thay vì bỏ qua. Auto_I2V không yêu cầu ảnh đầu vào; khi không chọn ảnh tham chiếu, ảnh khung đầu vẫn được tạo từ prompt qua profile T2I. Không có profile T2I/video sẵn sàng thì không enqueue và không giả thành công. Không bắt buộc LLM để tạo video từ prompt. Dùng prompt gốc nếu không có planner, hoặc nhập cảnh bằng tay. Tự tách kịch bản theo câu/dòng một cách deterministic nếu chọn; LLM local optional, không tự bịa narration nếu user chọn no voice. Một prompt không mặc định biến thành 10 cảnh khác nội dung; phải chọn clip/auto project.

## 2. Engine registry và nguồn xác minh

| Engine/profile candidate | Capability | Policy |
|---|---|---|
| ComfyUI + FLUX.1 schnell | T2I | local; license checkpoint cụ thể |
| ComfyUI + SDXL | T2I; image conditioning theo graph | local; check base/refiner/LoRA licenses |
| ComfyUI + Wan2.2 TI2V 5B | T2V/I2V | local; baseline M3 |
| ComfyUI + Wan2.2 I2V 14B | I2V; first/last nếu graph | local; hardware check |
| ComfyUI + Wan2.1 VACE | v2v/control/reference/first-last theo graph | local; verify exact control combinations |
| ComfyUI + LTX | T2V/I2V/other modes theo profile | local; version-specific |
| Google Flow | manual text/image/video/ingredients/extension theo account | browser handoff only, user thao tác |
| Google Gemini/Vertex video API | T2V/I2V/reference/extend tùy model | disabled mặc định, paid/unknown reject |
| VieNeu-TTS v3 Turbo / v3nano nếu có | TTS, clone nếu model hỗ trợ | local; pin SDK, weights, voice terms |
| Local LLM (optional) | scene planner/translation/narration | local; typed JSON; no dependency for simple clip |
| Manual import | image/video/audio | không phải AI provider |
| Fake/test | contract fixture | test only |

VACE motion workflows khác nhau; nếu graph chỉ control_video mà không support subject_image, không expose motion_transfer kết hợp. Không hứa Wan/LTX tái tạo chất lượng Flow. Image models khác có thể thêm qua adapter. FLUX.1 schnell repo ghi Apache-2.0, SDXL cần kiểm tra giấy phép model. VieNeu v3 Turbo open source; v4 proprietary API, không mặc định là miễn phí local. Không mặc định tất cả giọng preset có quyền thương mại: kiểm tra license/terms riêng. Đọc official docs khi triển khai, khóa model/checkpoint revision, graph SHA, code license, model license, output rights, required nodes và cost proof. Unknown capability disabled. Model discovery đọc từ backend và registry, không chỉ hardcode tên UI.

Nguồn chính thức đối chiếu 09/12/2026 (cần recheck lúc code):
- https://github.com/black-forest-labs/flux (FLUX schnell, license).
- https://github.com/Comfy-Org/docs/blob/main/tutorials/video/wan/vace.mdx (VACE reference/control/edit).
- https://docs.comfy.org/tutorials/video/wan/wan2_2 và https://docs.comfy.org/development/comfyui-server/comms_routes (Wan và API).
- https://github.com/pnnbao97/VieNeu-TTS (v3 Turbo, preset, cloning; v4 proprietary; SDK/runtime docs).
- https://support.google.com/flow/answer/16352836?hl=en (Flow feature/model matrix).
- https://support.google.com/flow/answer/16526234?hl=vi (credit policy).
- https://labs.google/fx/tools/flow (Flow product).
- https://ai.google.dev/gemini-api/docs/pricing.md (Veo API pricing, hiện mục Veo có paid và free không khả dụng cho model được liệt kê; không suy từ Flow web).
- https://support.google.com/youtube/answer/3376882 (Audio Library).
- Các nguồn baseline khác dùng khi phù hợp; chính sách ngày cũ không phải bằng chứng live quota.

## 3. Google Flow / Veo: thiết kế rõ ràng

User muốn chuyển động kiểu Google Flow, do đó phải có cả local alternative và manual Flow workflow. Không giả định Flow có public automation API hay dùng chung credit với Gemini API. Mọi model/feature/region/subscription thay đổi; hiển thị "kiểm tra trong Flow" nếu không biết. Không hardcode model đã sunset, không thu API key Flow giả.

Flow handoff card:
1. Chọn scene, text/image/first-last/references/video/extend phù hợp với capability user xác nhận từ Flow.
2. App chuẩn bị prompt gốc hoặc motion prompt (subject action, camera, environment motion, timing, continuity, negative constraints), file ảnh/video theo thứ tự và hướng dẫn thao tác. Xuất package với manifest + file media, Copy prompt, Open official Flow URL. Không tự upload, click hoặc đọc cookie.
3. Job trạng thái WAITING_EXTERNAL; user tạo clip trực tiếp trong Flow và tải về máy. User chọn Import result, gán đúng scene/attempt; nếu cần chọn generated/imported tool attribution tự khai báo. App ffprobe, hash, preview, xác nhận đúng scene, provenance=external_manual, provider_claim=google_flow_user_declared, license evidence status; không giả mạo API response. Không biết progress/credit thì hiển thị Unknown. Cho re-open package và resume sau restart; không tự coi file trong Downloads là đúng output.
4. Nếu clip có native audio, default strip; giữ khi user review rights và xác nhận. Cho chọn narration mới. Không xóa watermark hoặc provenance của provider.
5. Gemini/Vertex official adapter separate: only implement documented models/operations after verifying current official SDK API, region, data terms, license, explicit zero charge hard cap; nếu không đạt, status DISABLED_FREE_POLICY và show reason. No paid fallback, no auto billing. Flow manual và official API không chia sẻ auth hoặc job IDs.

Motion UI presets: camera static/pan/tilt/dolly/handheld; subject subtle walk/turn, environment wind/rain; strength/guidance/seed chỉ exposed khi workflow thực sự bind. Nếu chỉ hỗ trợ text, preset sinh suffix cho prompt và user thấy prompt effective. Không gọi một UI preset là capability native. Các motion control preprocess (pose/depth/edge) dùng graph pin version/license; user chọn FPS/trim/fit, preview control frames. Không suy đoán mặt/giọng hoặc danh tính người trong video. Audio-driven lip sync là P2 optional chỉ với workflow/license verified, không mặc định TTS tạo lip sync.

## 4. Kiến trúc ứng dụng

Giữ Python/PySide6, SQLite/SQLAlchemy/Alembic, Pydantic, HTTPX, Pillow, FFmpeg, pytest/pytest-qt, keyring, separate AI environments. Không đưa torch vào GUI. Local service ComfyUI và VieNeu chạy môi trường riêng; chỉ start process owned by app nếu user bật, bind localhost, no shell. TTS adapter dùng SDK version pin chạy subprocess JSON protocol hoặc documented localhost HTTP; không gọi proprietary cloud API nhầm local. Optional planner cũng process riêng. App không cần backend web server riêng.

```mermaid
flowchart TD
 U[Desktop UI] --> P[Project and Scene Service]
 P --> D[(SQLite and assets)]
 P --> W[Durable workflow DAG scheduler]
 W --> R[Capability and free policy router]
 R --> I[Image adapter ComfyUI]
 R --> V[Video adapter ComfyUI]
 R --> F[Flow manual handoff]
 R --> T[Local TTS adapter]
 R --> L[Optional local planner]
 I --> W
 F --> W
 V --> W
 T --> W
 W --> M[FFmpeg and subtitles]
 M --> Q[Rights and QA]
 Q --> O[MP4 WAV SRT manifest]
```

Repo bổ sung so với baseline: `domain/project.py`, `domain/scene.py`, `domain/task.py`, `domain/voice.py`, `application/dag.py`, `application/planner.py`, `application/handoff.py`, `application/voice_service.py`, `application/rights_gate.py`, `infrastructure/providers/image.py`, `video.py`, `comfyui.py`, `flow_manual.py`, `official_google.py` (disabled nếu không verified), `vieneu.py`, `local_llm.py`, `infrastructure/media/control.py`, `audio.py`, `subtitles.py`, `ui/project_page.py`, `scene_editor.py`, `image_page.py`, `motion_page.py`, `voice_page.py`, `handoff_page.py`, `compose_page.py`. Tên file có thể điều chỉnh nếu có lý do ghi trong ADR. Base provider tách typed ImageProvider, VideoProvider, SpeechProvider, Planner; common health/caps/license. Không tạo method generate_video cho speech provider. Không để UI trực tiếp gọi HTTP. Mọi provider phải cung cấp provenance, error codes, actual result descriptors.

## 5. Giao diện và UX chi tiết

Main window: sidebar Tạo nhanh / Dự án / Tạo ảnh / Chuyển động / Giọng đọc / Hàng loạt / Hàng đợi / Thư viện / Ghép video / AI Models / Âm thanh / Cài đặt. UI responsive desktop minimum 1100x700, keyboard navigation, tooltips Vietnamese, theme dark/light, no fake model online states.

Tạo nhanh: mode selector (auto/t2v/i2v/auto_i2v/v2v/motion_transfer/reference/first_last/extend), prompt required, negative optional, advanced mode controls; drag/drop and explicit asset roles start/end/subject/source/motion/reference. Source video preview trim, inspect FPS/duration/size. Show optional assets with clear remove actions. With no image: direct T2V or generate image first. Provider AUTO default, supported models only, show setup buttons for disabled. Motion prompt editable; camera presets append only visible text. Ratio 9:16 default, clip 5s requested (capability allows), preview native output vs 1080x1920 export, FPS export 30. Number variants 1 default/30 max, seed random persisted. Voice off by default for single clip; auto project can enable. Generate button performs validate and preflight; show exact jobs/cost status/data transfer before enqueue.

Project/scene editor: project name, prompt/script, target duration 45–60 sec default for Shorts project only, scene list ordered drag/drop, each scene mode + prompt + media role + image generation + motion prompt + actual/request duration + narration + voice profile + provider + seed + state. Add/duplicate/delete scene with dependency invalidation; duplicate creates new ID; editing completed scene creates revision, preserve previous outputs; preview selected image/clip/narration. Import CSV/JSON; scene assets map relative paths safely. AUTO PLAN optional: local LLM outputs strict scene JSON, user preview/edit, no research or external call without consent. For no planner, deterministic split by lines or single scene. Buttons Generate missing images / Generate clips / Generate narration / Generate all / Export; reuse successful unchanged outputs using hash cache. User can pin selected image variant before animation, auto select first valid only if auto approval selected. No silent source replacement.

Motion page: select video as motion source or source for v2v; select subject image when required; trim/pad/crop preview, strength only when mapped, control type list from profile; capability warnings, native Flow vs local labels; optional extracted frame thumbnails. First-last separate UI two slots. Extend preview original/continuation semantics, avoid duplicate seam; no infinite loop disguised as extension.

Voice page: tabs preset / clone / import recorded narration. Preset lists backend voices and language, preview test sentence Vietnamese, output audio WAV/MP3 optional. Clone: import WAV/MP3/M4A or record via mic with permission; select clean short segment, play source, enter transcript if backend requires, confirm rights/consent and intended use; create profile; preview generated sample and require user approve profile before use in batch; delete profile with revocation. No automatic extraction of speaker from uploaded clip unless explicitly selected and authorized. No famous voice dropdown. Show local processing and no network by default. Controls speed only if native or explicit FFmpeg atempo postprocess; no misleading emotion/accent controls. Store version/ref checksum, no raw audio in log. User can choose same voice across scenes.

Queue: task DAG rows (project/scene/stage), child task progress only real/null, parent completed/total tasks not time estimate. WAITING_EXTERNAL and WAITING_APPROVAL prominent, Resume, Cancel, Retry eligible node, logs redacted. Library: tabs image/raw clip/final video/audio, provenance, resolution, duration, model version, license state, preview, reuse, delete only if not referenced. Flow handoff: package folder, Copy prompt, open Flow, import result, review. Export: timeline ordered, trim, no music default, narration/SFX tracks, optional SRT/ASS, burn captions toggle, preview rights and actual output, export file picker. Settings: FFmpeg/Comfy/VieNeu paths, disk/cache, provider capabilities, consent, audio rights, data retention, language, logs, backup. First-run wizard lets app use import/compose without AI hardware.

## 6. Typed data contracts and DB migration

V3 input schema version=3; mode exact enum in §1. Distinct `ProjectInput` and `SceneInput`, `SpeechRequest`, `ProviderCapabilities`, `TaskSpec`, `AssetManifest`. Use Pydantic strict/extra forbid. No arbitrary path fields inside internal requests; external import resolves paths under chosen directory, copies into asset store, assigns UUID. Example JSON is import format with relative paths, not direct internal DTO. Files verified MIME/content/duration/size and hashes. All text Unicode; prompt max configurable 8000 chars default, narration split by actual model token length, not truncate silently.

`SceneInput`: id UUID, revision int, ordinal int, mode visual mode, prompt str, negative_prompt nullable, image_prompt nullable, motion_prompt nullable, asset_roles dict enum->list[UUID], requested_duration_ms nullable, aspect_ratio, seed nullable, native_preset, provider_preference auto/profile_id/manual_flow, image_profile nullable, audio_mode none/preset/clone/imported, narration_text nullable, voice_profile_id nullable, narration_asset_id nullable, audio_timing fit_video/extend_video/manual, settings_json typed profile override, allow_auto_image_approval bool. `ProjectInput`: id, title, mode clip/project/batch, global_prompt nullable, target_duration_ms nullable, export config, scenes[], free_only true, publish false. `SpeechRequest`: text, locale vi-VN, preset_id or voice_profile_id exactly one, engine_profile, ref asset ID if required resolved from approved profile, transcript nullable, seed/rate optional if supported, output PCM WAV. Voice clone cannot supply arbitrary URL or profile without valid consent. `ProviderCapabilities` add input_roles, supported combinations, max refs, video durations/fps/resolution, control types, model revision, output kinds, native audio flag, speech languages, preset ids, clone requirements, data_location, price status, free cap verified timestamp. Capabilities not inferred from model name. Validate mode + roles + graph bindings before submit. `TaskSpec`: type PLAN/IMAGE_GEN/IMAGE_REVIEW/VIDEO_PREP/VIDEO_GEN/FLOW_HANDOFF/TTS/SUBTITLE/COMPOSE/QA/EXPORT; deps ids, immutable request snapshot, effective config hash, provider profile, cache key, result asset IDs, resource_class, consent refs.

Baseline tables retained; extend assets.kind for subtitle/control/manifest, source_type with ai_generated/external_manual/user_import/test_fixture. Add migrations:

| Table | Columns/constraints |
|---|---|
| projects | id PK, title, revision, input_json, target_duration_ms, state, created_at, updated_at |
| scenes | id PK, project_id FK, ordinal, revision, mode, input_json, effective_json, state, unique(project_id,ordinal) |
| scene_assets | scene_id FK, revision, role, position, asset_id FK, unique(scene_id,revision,role,position) |
| tasks | id PK, project_id FK, scene_id nullable FK, scene_revision, kind, state, request_json, effective_json, cache_key, version, created_at, updated_at |
| task_deps | task_id FK, prerequisite_id FK, unique pair; reject cycles/cross-project |
| task_attempts | id PK, task_id FK, attempt_no, external_id, lease, heartbeat, submission_intent, state, error_code, result_meta_redacted; unique task/attempt |
| task_outputs | task_id FK, asset_id FK, role, ordinal, unique task/role/ordinal |
| handoffs | id PK, task_id FK unique, package_path, provider, mode, created_at, imported_asset_id nullable, reviewed_at nullable |
| voice_profiles | id PK, kind preset/clone, engine_profile_id, preset_id nullable, reference_asset_id nullable, transcript nullable, consent_id nullable, state, revision, created_at |
| voice_consents | id PK, scope, owner_label optional, attested_by_user, allowed_use, evidence_asset_id optional, granted_at, revoked_at nullable, retention_days nullable |
| asset_rights | id PK, asset_id FK, intended_use, source_url, license_ref, evidence_asset_id, status, checked_at, reviewer, attribution |
| export_records | id PK, project_id FK, project_revision, final_asset_id, no_music_asset_id nullable, srt_asset_id nullable, manifest_path, rights_state, qa_state |

Use baseline jobs for single generation or migrate to tasks as canonical scheduler; avoid double schedulers. If keeping jobs, map task external attempt to existing attempts, one source of truth documented. DB uses WAL + FK + transactions, lease/CAS, UTC, no secrets. Voice reference and derived embedding private local; store outside export bundles, restrict permissions, no sync by default. Revocation blocks queued future syntheses; invalidate voice cache; stop pending clone tasks, report existing outputs and allow user manage them without deleting unrelated data. Delete unreferenced sample/embedding/evidence on user request according to retention/dependency rules.

## 7. DAG scheduler and routing

Dependencies: for auto_i2v, IMAGE_GEN -> optional IMAGE_REVIEW -> VIDEO_GEN; t2v/i2v direct VIDEO_GEN after prep; V2V/motion/extend prep -> VIDEO_GEN; Flow uses FLOW_HANDOFF -> validate/import; TTS can run independently after narration and consent ready. Per scene VIDEO_GEN and optional TTS feed timing reconcile; SUBTITLE derives from actual audio/timestamps; project COMPOSE depends on chosen scene outputs, QA then EXPORT. Project revision freezes when queue created. No circular deps. A failed image blocks descendant video, independent scenes continue. Changing one scene revision invalidates only dependent tasks and export; no rerender unaffected audio/video. Build acyclic graph in transaction and validate topological order. Persist random seeds before run. Cache key hash of mode + prompt + input hashes + provider revision + graph hash + effective params + consent state (for speech); no cross-revision reuse unless hash and rights valid. Reuse raw only if probe validates and file exists. User can force regenerate with new seed; don't reuse revoked voice.

Task state baseline plus WAITING_DEPENDENCY, WAITING_EXTERNAL, WAITING_APPROVAL, BLOCKED_DEPENDENCY, RECONCILE_REQUIRED. Pending tasks with all deps SUCCEEDED -> QUEUED; with failed/cancelled mandatory deps -> BLOCKED_DEPENDENCY; no worker claim wait states. Handoff resumes only after validated import; image review only explicit approval; voice consent recheck immediately before synth and export. Parent project derives state based on children; partial export only if user explicitly selects subset and manifest marks missing scenes. Retry node not entire project, no repeated provider POST after timeout with ambiguous acceptance. Cancel downstream descendants; do not interrupt unrelated shared GPU jobs. App restart reconciles leased tasks with external_id/history, no double submission. UI overall count not fabricated time percent. Baseline heartbeat/retry/timeouts apply.

Router filter order: enabled + ready + exact mode/roles + model graph license and output terms + local resource compatibility + FREE_ONLY cost evidence + consent for third-party transfer + profile settings. Rank by user preference, benchmark, native size/time, no hidden paid fallback. If unavailable show actionable reasons. Manual Flow offered separately, not automatically selected as fully automated fallback. Separate CPU/GPU/resource locks (Comfy one GPU job default, TTS CPU one default), respect shared GPU memory, no parallel GPU TTS by default. Download size and disk free preflight, no unconditional model install. Local iGPU/CPU video may be impractical; offer user-managed remote Comfy or manual Flow. Unknown hardware status = unverified; smoke test required. Test fixture disabled in production. No autonomous changes to prompt, model, crop, duration when retry; suggest settings then user accepts.

## 8. Adapter implementation and asset pipelines

### 8.1 Image
Reuse ComfyUI lifecycle from baseline §12, extend typed profile output kind=image. Import official API-format FLUX/SDXL graph, bind prompt, seed, size, negative only if supported. Verify node classes, model file revisions and license; reject partner/paid/network nodes. T2I output via documented `/history` and `/view`, descriptor validated, image decode with Pillow, actual dimensions checked; reject corrupt/suspicious oversized files; store PNG/JPEG asset with metadata and SHA256. Multiple variants each own seed/asset. For auto_i2v, reference exact selected image asset and derived fit/crop asset to video graph; preserve original. Do not treat generated image as video. UI shows native image. If user supplied prompt only and selected direct T2V, no image task required.

### 8.2 Video and motion
Baseline §12 API lifecycle for T2V/I2V. Add mode-specific upload of source/reference media only through documented server/installed node routes or approved local input root with atomic safe copy. Do not assume image upload accepts video; validate installed workflow/version and allowed input path. For remote video transfer, require consent and supported endpoint, no arbitrary file write. Profile maps named semantic roles to exact node/input positions, preserves list order, supports separate preprocess nodes and result output type. Source video normalize to profile dimensions/timebase, trim only user selected range, FFprobe both input/effective result, keep audio separate. VACE graph test independently for control/reference/v2v and first-last; don't claim one graph supports all. Export actual generated frames via documented video output/ordered image sequence and explicit FPS. Extend profile states output_kind=continuation or full_extended; FFmpeg stitches only continuation when needed, validates seam and actual duration, keep original untouched. Motion transfer test uses an authorized actor clip and image, manually compare subject identity consistency, motion match and artifacts; score creative assessment, not guarantee. Don't use unauthorized footage. Optional interpolation/upscale separate provenance (not native resolution or additional generated content). Use 9:16 export fit by pad/crop chosen, no stretching; generated clip native resolution displayed.

### 8.3 Speech (local priority)
VieNeu-TTS adapter uses documented local SDK for pinned release, preferably CPU-compatible v3nano where available and capable; select v3 Turbo for preset/clone if hardware supports. Before install, verify official repo/model card, package dependencies, disk, CPU/GPU, license for model and preset, language support. App asks user to approve model download. Run environment separately, health check and list presets using actual SDK; do not assume hardcoded voices/IDs. Example upstream SDK syntax at check: `from vieneu import Vieneu` and `Vieneu(mode="v3turbo")` per repo; verify import and exact inference method for installed version, no fabricated methods/endpoints. If SDK HTTP mode is used, bind localhost and verify docs; proprietary v4 cloud never default. Local wrapper contract owned by this project, not upstream API: stdin/stdout JSONL typed messages `{request_id, operation, payload}` / `{request_id,status,artifacts,error}` or localhost equivalent. Operations health/list_voices/synthesize/shutdown; child process timeouts, clean cancel, separate stderr log redacted; safe path handles relative to workspace. No shell execution from prompt. Use real voice preview test before full scene. CPU benchmark. No paid API fallback.

Preset TTS: normalize Vietnamese punctuation/Unicode (NFC), preserve text and numbers unless explicitly expanded; no text truncation. User selects valid preset and speech text, split sentence chunks according to model context limit; synthesize each, validate audio, join with controlled pause; store actual WAV. Clone: sample clip user records/imports with consent, select a clean segment (v3 Turbo docs indicate 3–8 seconds; actual profile decides), mono/sample rate per backend, avoid music/overlap; FFprobe check length/quality (RMS, clipping, silence), offer rerecord, not guess identity. If model requires transcript, prompt user or optional local ASR with review. Use actual SDK reference encoding/synthesis; never label generic preset as clone. No sending sample to remote by default. Store profile/reference checksums and consent; show local preview and human approval. Reject revoked/expired/unknown consent at execution. No clone templates of celebrities or voice impersonation for deception. User may export audio independently; no forced video. Do not claim match percentage unless measured and methodology explained; no biometric identity inference.

### 8.4 Audio / subtitles / final assembly
Default no background music. Voice + optional verified SFX/music import. Follow baseline audio rights gate, include user-owned or verified YouTube Audio Library (track terms, attribution, source, evidence, SHA256, review timestamp). AI-generated music not automatically safe; unknown or restricted assets blocked from production. Original audio from AI/provider/source video removed by default, user can retain only if rights reviewed. No scraping popular songs, remix to dodge Content ID, or stripping watermarks. Export `no_music.mp4` with same permitted narration/SFX when requested; if voice rights blocked, do not use it even in no_music version. File license checks local only; YouTube private upload/manual Checks before publish, no guarantee zero claims/monetization. Record realistic AI content disclosure note for upload where applicable; no automatic publication.

Audio timing strategy: each scene uses actual clip duration from FFprobe. If narration longer: default ask to shorten text, select longer generation/extension or adjust pace within user-approved bounds; never silently cut words or freeze video. If shorter: pad silence/keep verified ambience. Speech alignment use actual sentence chunk durations; optional forced aligner with verified local model for finer timestamps. SRT UTF-8 monotonic nonoverlap, `start < end <= final_duration`, preserve Unicode, max line length configurable; distinguish approximate sentence-level from word-aligned. Burn optional via ASS with installed Vietnamese-capable font (check glyphs, no font redistributing without permission), sidecar SRT always when enabled. Mix WAV at common sample rate 48k for final AAC; voice foreground, music ducking, configurable gains, loudness target e.g. -16 LUFS and true peak -1 dBTP as app defaults not YouTube requirement; measure output if supported. Do not add audio placeholder and claim real voice. Use FFmpeg subprocess argv without shell, explicit mapping, bounded timeout/progress, `.part.mp4`, atomic replace after actual FFprobe and decode. H.264 yuv420p / AAC, CFR 30 default, faststart, actual duration check; baseline concat normalization. If no audio desired, no audio track or explicit silence track labeled. Preserve originals.

### 8.5 Project export and manifests
`workspace/projects/<id>/revisions/<n>/scenes/<id>/` stores references to immutable assets; no redundant uncontrolled copies. User export folder: `final.mp4`, optional `no_music.mp4`, `subtitles.srt`, `narration.wav` if requested, `manifest.json`, `credits.txt`, `qa_report.json`; optional ordered raw clips and images. Manifest contains project/scene IDs, selected provider/mode, native and export sizes, durations, seeds, model/graph revision, generated/imported/external origin, input/output hashes, prompts only if user requests, rights status and attribution, AI disclosure note, timestamps, actual tests, missing scenes, voice consent ID only (no raw voice/sample/embedding/transcript or secrets). Manual handoff provider claims user-declared. Export assets outside workspace only via user file picker, never overwrite without approval. Cache and backup policy baseline, with consent-sensitive audio excluded from shared bundles.

## 9. Import, batch and examples

Modes: variants of same prompt/image; each image/video separate clip; per-row mixed inputs; project multiple scenes; standalone TTS batch. One batch max 30 scenes/jobs initially (count actual tasks separately), max concurrency based on resource. Preview import validation row-by-row with invalid reasons; no partial enqueue unless explicit valid-only selection. Relative paths resolved under selected import folder; reject absolute paths, `..`, symlinks escaping root, missing/untrusted media. Legacy V2 CSV maps image_asset_path -> start_image, t2v etc per baseline. V3 CSV columns: scene_name,mode,prompt,start_image,end_image,subject_image,background_image,source_video,motion_video,reference_images_json,narration_text,voice_profile_id,provider,aspect_ratio,duration_ms,seed. JSON recommended for mixed media, schema in examples. Voice sample path not accepted in batch: use already approved profile IDs to avoid bulk unauthorized cloning. Each scene can use different modes and sources; final project merges in order; if independent variants user selects output, never merge automatically unless compose selected. Export manifest records source mapping and all failures. A batch retry only failed nodes, not successful expensive inference.

## 10. Errors and security

Extend baseline error taxonomy: NO_IMAGE_ENGINE, NO_VIDEO_ENGINE, NO_SPEECH_ENGINE, UNSUPPORTED_MODE, INCOMPATIBLE_ROLE, MODEL_LICENSE_UNVERIFIED, FREE_CAP_UNKNOWN, CLOUD_UPLOAD_NOT_APPROVED, FLOW_WAITING_USER, FLOW_IMPORT_INVALID, VOICE_CONSENT_REQUIRED, VOICE_CONSENT_REVOKED, VOICE_SAMPLE_INVALID, VOICE_MODEL_UNAVAILABLE, SPEECH_TOO_LONG, DEPENDENCY_FAILED, CYCLE_DETECTED, SUBTITLE_ALIGNMENT_FAILED, RIGHTS_BLOCKED, NATIVE_EXTENSION_UNAVAILABLE. Each typed error has human Vietnamese message, next action, retryable boolean; not all retryable. Sanitize provider error raw data, credentials via keyring, no prompt injection from external graph/metadata/LLM response: treat content as untrusted data, validate schema; no execution of arbitrary model-generated shell code. No blind downloads, no public listening port, no arbitrary URLs; restrict localhost/user-approved backend, validate redirects, reject untrusted hosts, bounded downloads. User consent per remote service and asset type, no voice uploads by default. User can remove voice profile and data, inspect what leaves device. No telemetry by default. Cancel/restart recovery tests required. No license unknown content production export; allow user review/import under permitted conditions, not automatically rights-cleared.

## 11. Milestones (replace baseline §24)

M0 Foundation: preserve desktop/database/storage/settings architecture; add migrations and typed DTOs; real launch on available OS. Build environment setup and first-run checks; no model download without permission.
M1 Core UI/input/FFmpeg: prompt-only, image/video/audio imports, project editor, library, actual compose MP4 from imports; no AI badge for imported output. Baseline tests relevant.
M2 Queue & DAG: persistence, task dependency resolution, retries, resume, cancel, typed provider contracts with test fixtures, batch and export. Test no double submission and edit revisions.
M3 Real video MVP: ComfyUI Wan I2V and T2V verified graph(s). Real generated clip from prompt without image, and from image+prompt; record actual hashes, provider metadata, ffprobe, decode. No real runtime -> BLOCKED_REAL_ENGINE not passed. This is priority before polish.
M4 Image generation & auto_i2v: FLUX/SDXL verified T2I profile, actual image, feed output into real I2V, output actual MP4. Test pipeline with no input images. Optional planner after basic workflow works.
M5 Voice: VieNeu local preset speech and consented clone smoke test, preview, profile management, WAV validation, narration mix/subtitles and no-music export. Verify Vietnamese speech by listening if possible; automated test cannot prove human voice quality; mark manual QA pending if not listened.
M6 Video controls: verified VACE V2V, reference/control motion, first-last, extend when supported; add manual Flow handoff (not automatic API). For unavailable workflows mark blocked individually, no fake switches. Optional official cloud free API only if independently verified; not release requirement.
M7 Batch + all-in-one: multiple scenes with mixed inputs and generation, optional narration, export final Shorts, no music/rights check, cancel/resume, cost gate. Test one real mixed project with hardware; test 30 tasks with fakes separately, no unnecessary mass GPU spend.
M8 Hardening/packaging: PyInstaller onedir for available OS, accessibility, backup/restore, license review, exact install/run docs, benchmarks and status report. No need to bundle model weights; build on each supported OS and report untested OS.

Definition of Done: `IMPLEMENTATION_STATUS.md` contains each feature and test ID, actual command, version, date, observed evidence, pass/fail/blocked/skip reason; no claims based on fake tests. User should be able to enter only a prompt, receive AI video via real T2V or real T2I->I2V, optionally narrate with local voice/approved clone, then export valid MP4. Separately verify I2V and other modes where engine supports. If unavailable GPU, exact blocker and setup guidance; continue supported development, never silently substitute slideshow. Do not mark full product done just because compose or UI works. User approvals required for large downloads/driver install/remote upload/paid requests (paid disallowed in FREE_ONLY); do not wait for unnecessary confirmation to code local parts.

## 12. V3 acceptance tests (in addition to baseline compatible T01–T50)

| ID | Scenario | Required evidence |
|---|---|---|
| V301 | Prompt-only direct T2V | actual AI clip, provider ID/hash, ffprobe; real engine |
| V302 | Prompt-only auto_i2v | actual generated image then actual I2V clip with asset dependency; real engine |
| V303 | Image optional | UI permits T2V without upload; I2V requires image |
| V304 | T2I variant | different persisted seeds, valid decoded images; real engine for acceptance |
| V305 | Unsupported reference combinations | rejected before submit, explanation |
| V306 | Real V2V | authorized clip + prompt, generated output not source copy; real workflow |
| V307 | Motion transfer | subject and motion roles distinct, verified graph, actual generated clip, human motion QA |
| V308 | First-last | both required inputs mapped, actual output and endpoint visual review |
| V309 | Extend | actual added frames/continuation; no loop/pad disguised as AI |
| V310 | Flow handoff | package, browser URL, WAITING_EXTERNAL, restart/resume, validated import provenance |
| V311 | Flow free credits | no automated account calls, quota unknown shown, no fake progress |
| V312 | Official paid/unknown API | blocked before network call, test HTTP spy zero requests |
| V313 | Vietnamese preset TTS | actual nonempty PCM WAV, audio probe, human listen pending or pass |
| V314 | Clone no consent | no synthesis or upload; typed error |
| V315 | Consented clone | actual SDK reference inference WAV; preview/approval + manual QA |
| V316 | Consent revocation | queued clone blocked, cache invalidated, no new audio generated |
| V317 | Voice reference invalid | noisy/short/empty input actionable, no silent default voice |
| V318 | Speech overflow | no truncation; UI resolution required; timing test |
| V319 | SRT timing | ordered nonoverlap, last <= output duration, Unicode verified |
| V320 | No music | invalid track excluded, permitted narration retained, ffprobe/decode |
| V321 | Unknown native clip audio | stripped by default, no unauthorized audio retained |
| V322 | Mixed project | prompt-only + image + imported/controlled video + speech, actual output where available; provenance |
| V323 | Image task fails | dependent clip blocked, independent tasks continue |
| V324 | Crash after image generated | reuse validated image, don't regenerate unnecessarily |
| V325 | Crash before external ID saved | reconcile required, no duplicate POST |
| V326 | Scene edit | invalidate affected downstream only, preserve previous output |
| V327 | DAG cycle | transaction rejects |
| V328 | Batch 30 mocked | order/state valid, no duplicate, cancellation and retry pass |
| V329 | Unknown free cap | disabled with reason; no auto account creation or paid fallback |
| V330 | No compatible GPU | clear setup and import mode still works; no pretend video |
| V331 | Voice private bundle | manifest contains no voice sample, embedding, transcript or secrets |
| V332 | Path traversal / unsafe graph | rejected before disk/network action |
| V333 | Native 480p to 1080 export | UI/manifest differentiate, output dimensions correct |
| V334 | Missing model/license | disabled, exact setup info, no unapproved download |
| V335 | Actual app packaging | app launches, imports file, compose succeeds on tested OS |
| V336 | No image and no planner | single prompt route works, no LLM dependency |
| V337 | Manual result invalid | corrupt/wrong scene clip rejected or requires explicit review |
| V338 | Concurrent TTS/GPU | resource limits respected, UI responsive |
| V339 | Partial project export | explicit user choice, missing scenes listed, not called full project |
| V340 | Full real workflow | prompt-only + AI video + Vietnamese voice + valid 9:16 MP4, provenance and rights evidence |

Do not count mock tests as real smoke tests. For V306–V309, record unsupported profile as blocked/disabled, not pass. V301–V302, V313, V315, V340 essential to verify advertised modes; V315 requires authorized sample supplied by user/test speaker, never pull random sample. V340 can run with consented preset instead of clone; clone tested separately. Keep test suite reproducible without paid network.

## 13. Execution command for desktop coding agent

Read AGENTS.md, this V3 spec and baseline completely. Inspect existing repository before changes. Implement M0–M8 in order, write actual files, execute tests, fix issues, keep a status file. First prioritize prompt-only and image+prompt real AI video, then auto image, voice and motion. Do not stop at plan or generate placeholder video. Use Vietnamese interface. Use official providers, strict free policy, preserve user data. If hardware or model missing, continue testable work, document exact limitation and setup steps. Keep project running after each milestone. Do not replace architecture without explaining ADR. BEGIN IMPLEMENTATION NOW.
