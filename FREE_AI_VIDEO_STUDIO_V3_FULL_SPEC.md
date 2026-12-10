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

T2V route trực tiếp nếu model hỗ trợ. Auto_I2V sinh ảnh bằng engine image rồi dùng đúng asset output làm start_image. Auto Video mặc định khi không có ảnh: chọn direct T2V hoặc auto_i2v theo setting; nếu user yêu cầu I2V mà thiếu ảnh, đề xuất Auto I2V, không tự sinh ảnh ngầm. Không bắt buộc LLM để tạo video từ prompt. Dùng prompt gốc nếu không có planner, hoặc nhập cảnh bằng tay. Tự tách kịch bản theo câu/dòng một cách deterministic nếu chọn; LLM local optional, không tự bịa narration nếu user chọn no voice. Một prompt không mặc định biến thành 10 cảnh khác nội dung; phải chọn clip/auto project.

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

Modes: variants of same prompt/image; each image/video separate clip; per-row mixed inputs; project multiple scenes; standalone TTS batch. One batch max 30 scenes/jobs initially (count actual tasks separately), max concurrency based on resource. Preview import validation row-by-row with invalid reasons; no partial enqueue unless explicit valid-only selection. Relative paths resolved under selected import folder; reject absolute paths, `..`, symlinks escaping root, missing/untrusted media. Legacy V2 CSV maps image_asset_path -> start_image, t2v etc per baseline. V3 CSV columns: scene_name,mode,prompt,start_image,end_image,subject_image,source_video,motion_video,reference_images_json,narration_text,voice_profile_id,provider,aspect_ratio,duration_ms,seed. JSON recommended for mixed media, schema in examples. Voice sample path not accepted in batch: use already approved profile IDs to avoid bulk unauthorized cloning. Each scene can use different modes and sources; final project merges in order; if independent variants user selects output, never merge automatically unless compose selected. Export manifest records source mapping and all failures. A batch retry only failed nodes, not successful expensive inference.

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


---

# APPENDIX — V2 CORE BASELINE (V3 overrides conflicting instructions)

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


---

# APPENDIX — AGENT INSTRUCTIONS

# AGENTS — Free AI Video Studio V3.0

Build the actual Python/PySide6 desktop application in this workspace. Read `docs/01_V3_MASTER_SPEC.md` first, then `docs/02_CORE_BASELINE.md` fully. V3 overrides V2 on any conflict; implement one app, not two. Read examples. Preserve existing working code and data; migrate, do not erase.

Core requirement: prompt alone OR prompt with optional images/videos -> real AI-generated video. Also text-to-image -> image-to-video, video-to-video, motion reference, first/last frame, extension where verified, local Vietnamese TTS and consented voice cloning, batch/project composition and MP4 export. Google Flow is an official browser/manual handoff with import; no private API, cookie, quota bypass or implied automated free Veo API. Strict FREE_ONLY, no paid calls or unapproved remote upload. Do not require image input for text-to-video. Do not make a trend research or YouTube management app. No false claims or placeholder buttons. No unauthorized voice cloning. No unapproved large model downloads or driver changes.

Follow V3 M0–M8, SQLite migrations, typed contracts, persistent DAG, profile-based ComfyUI, separate local speech runtime, FFmpeg and rights rules. Run actual tests and record pass/fail/blocked/skip, commands and evidence in IMPLEMENTATION_STATUS.md. Real tests require actual engines; fixtures only in tests, never mark real generation as passed using them. Continue supported work when external dependencies are missing. Verify current official docs/licenses before integrating. Vietnamese UI. Do not stop after a development plan. Begin now.


# APPENDIX — V3 EXAMPLE

```json
{
  "schema_version": 3,
  "title": "Một ngày năm 2003",
  "free_only": true,
  "publish": false,
  "export": {"aspect_ratio": "9:16", "width": 1080, "height": 1920, "fps": 30, "music_mode": "none", "subtitles": true},
  "scenes": [
    {"name": "Cảnh 1", "mode": "t2v", "prompt": "A quiet Vietnamese village at dawn in 2003, gentle camera movement", "duration_ms": 5000, "provider": "auto", "narration_text": "Ngày ấy, chúng ta thức dậy cùng tiếng gà gáy."},
    {"name": "Cảnh 2", "mode": "auto_i2v", "prompt": "Vietnamese countryside in 2003, vintage realism", "image_prompt": "A small village grocery shop in Vietnam in 2003", "motion_prompt": "A slow handheld camera moves past the shop, leaves sway gently", "duration_ms": 5000, "provider": "auto"},
    {"name": "Cảnh 3", "mode": "i2v", "prompt": "Slow dolly forward, natural wind in rice fields", "assets": {"start_image": ["media/scene03.jpg"]}, "duration_ms": 5000, "provider": "auto"},
    {"name": "Cảnh 4", "mode": "motion_transfer", "prompt": "Natural walking motion, consistent subject and environment", "assets": {"subject_image": ["media/subject.png"], "motion_video": ["media/authorized_motion.mp4"]}, "duration_ms": 5000, "provider": "auto"}
  ]
}
```

# APPENDIX — V3 IMPORT SCHEMA

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "V3 project import example contract",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "title",
    "free_only",
    "publish",
    "export",
    "scenes"
  ],
  "properties": {
    "schema_version": {
      "const": 3
    },
    "title": {
      "type": "string",
      "minLength": 1
    },
    "free_only": {
      "const": true
    },
    "publish": {
      "const": false
    },
    "export": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "aspect_ratio",
        "width",
        "height",
        "fps",
        "music_mode",
        "subtitles"
      ],
      "properties": {
        "aspect_ratio": {
          "enum": [
            "9:16",
            "16:9",
            "1:1"
          ]
        },
        "width": {
          "type": "integer",
          "minimum": 2
        },
        "height": {
          "type": "integer",
          "minimum": 2
        },
        "fps": {
          "type": "integer",
          "minimum": 1
        },
        "music_mode": {
          "enum": [
            "none",
            "verified_import"
          ]
        },
        "subtitles": {
          "type": "boolean"
        }
      }
    },
    "scenes": {
      "type": "array",
      "minItems": 1,
      "maxItems": 30,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "name",
          "mode",
          "prompt"
        ],
        "properties": {
          "name": {
            "type": "string",
            "minLength": 1
          },
          "mode": {
            "enum": [
              "t2v",
              "i2v",
              "auto_i2v",
              "v2v",
              "motion_transfer",
              "reference_to_video",
              "first_last",
              "extend"
            ]
          },
          "prompt": {
            "type": "string",
            "minLength": 1,
            "maxLength": 8000
          },
          "negative_prompt": {
            "type": "string"
          },
          "image_prompt": {
            "type": "string"
          },
          "motion_prompt": {
            "type": "string"
          },
          "assets": {
            "type": "object",
            "additionalProperties": false,
            "properties": {
              "start_image": {
                "type": "array",
                "items": {
                  "type": "string",
                  "minLength": 1
                },
                "minItems": 1,
                "maxItems": 1
              },
              "end_image": {
                "type": "array",
                "items": {
                  "type": "string",
                  "minLength": 1
                },
                "minItems": 1,
                "maxItems": 1
              },
              "subject_image": {
                "type": "array",
                "items": {
                  "type": "string",
                  "minLength": 1
                },
                "minItems": 1,
                "maxItems": 1
              },
              "source_video": {
                "type": "array",
                "items": {
                  "type": "string",
                  "minLength": 1
                },
                "minItems": 1,
                "maxItems": 1
              },
              "motion_video": {
                "type": "array",
                "items": {
                  "type": "string",
                  "minLength": 1
                },
                "minItems": 1,
                "maxItems": 1
              },
              "reference_images": {
                "type": "array",
                "items": {
                  "type": "string",
                  "minLength": 1
                },
                "minItems": 1
              },
              "mask": {
                "type": "array",
                "items": {
                  "type": "string",
                  "minLength": 1
                },
                "minItems": 1,
                "maxItems": 1
              }
            }
          },
          "duration_ms": {
            "type": "integer",
            "minimum": 1
          },
          "provider": {
            "type": "string"
          },
          "seed": {
            "type": "integer",
            "minimum": 0
          },
          "narration_text": {
            "type": "string"
          },
          "voice_profile_id": {
            "type": "string",
            "format": "uuid"
          },
          "aspect_ratio": {
            "enum": [
              "9:16",
              "16:9",
              "1:1"
            ]
          }
        },
        "allOf": [
          {
            "if": {
              "properties": {
                "mode": {
                  "const": "i2v"
                }
              },
              "required": [
                "mode"
              ]
            },
            "then": {
              "required": [
                "assets"
              ],
              "properties": {
                "assets": {
                  "required": [
                    "start_image"
                  ]
                }
              }
            }
          },
          {
            "if": {
              "properties": {
                "mode": {
                  "const": "v2v"
                }
              },
              "required": [
                "mode"
              ]
            },
            "then": {
              "required": [
                "assets"
              ],
              "properties": {
                "assets": {
                  "required": [
                    "source_video"
                  ]
                }
              }
            }
          },
          {
            "if": {
              "properties": {
                "mode": {
                  "const": "motion_transfer"
                }
              },
              "required": [
                "mode"
              ]
            },
            "then": {
              "required": [
                "assets"
              ],
              "properties": {
                "assets": {
                  "required": [
                    "subject_image",
                    "motion_video"
                  ]
                }
              }
            }
          },
          {
            "if": {
              "properties": {
                "mode": {
                  "const": "reference_to_video"
                }
              },
              "required": [
                "mode"
              ]
            },
            "then": {
              "required": [
                "assets"
              ],
              "properties": {
                "assets": {
                  "required": [
                    "reference_images"
                  ]
                }
              }
            }
          },
          {
            "if": {
              "properties": {
                "mode": {
                  "const": "first_last"
                }
              },
              "required": [
                "mode"
              ]
            },
            "then": {
              "required": [
                "assets"
              ],
              "properties": {
                "assets": {
                  "required": [
                    "start_image",
                    "end_image"
                  ]
                }
              }
            }
          },
          {
            "if": {
              "properties": {
                "mode": {
                  "const": "extend"
                }
              },
              "required": [
                "mode"
              ]
            },
            "then": {
              "required": [
                "assets"
              ],
              "properties": {
                "assets": {
                  "required": [
                    "source_video"
                  ]
                }
              }
            }
          }
        ]
      }
    }
  }
}
```
