# BUG FIX REPORT

- Date: 2026-04-26
- Scope: P0/P1/P2 hardening (evidence-based) for ComfyUI connectivity, hardware detection, safe process control.

## Fixed

### 1) ComfyUI health check was too shallow / ambiguous
- **File:** `src/free_video_studio/application/environment.py`
- **Problem:** `check_engine()` only treated HTTP 200 as reachable and returned raw `ConnectError` text; no URL normalization, no timeout/DNS classification, no JSON/structure validation, no explicit loopback proxy handling.
- **Fix:** Added `_normalize_engine_url()` (strips `/system_stats|/prompt|/queue|/object_info|/history`), `classify_engine_error()` (timeout/refused/DNS/invalid URL), loopback-safe httpx client (`trust_env` disabled for loopback), JSON parse validation, and minimal ComfyUI structure check (`system`/`devices` keys). Returns actionable Vietnamese details.
- **Evidence:** `tests/unit/test_environment_check.py` covers refused/timeout/invalid JSON/non-ComfyUI JSON/ready/URL normalization/DNS.

### 2) Hardware detection was NVIDIA-only and had false vendor classification risk
- **File:** `src/free_video_studio/infrastructure/hardware.py`
- **Problem:** Only `nvidia-smi` was used; non-NVIDIA GPUs reported as missing. Naive vendor detection could misclassify Intel "Corporation" as AMD (contains "ati").
- **Fix:** Added `lspci` GPU inventory + vendor classification (nvidia/amd/intel/unknown) with safe ATI matching; merged NVIDIA details when present; added torch runtime probe (`cuda/hip/mps/version/available`) without guessing VRAM; exposed `gpu_vendor`, `gpus`, `torch` in `HardwareInfo`.
- **Evidence:** The audited machine reports integrated Intel graphics correctly (`gpu_vendor=intel`, `vram_total_mib=null`, torch missing). `tests/unit/test_hardware.py` passes.

### 3) Unsafe ComfyUI process control in UI
- **Files:** `src/free_video_studio/ui/pages/providers_page.py`, `src/free_video_studio/application/comfy_manager.py` (new), `src/free_video_studio/ui/main_window.py`
- **Problem:** UI started ComfyUI via ad-hoc `QProcess` with user command split and blocking `waitForStarted`; stop used raw terminate/kill on stored process; no readiness verification/state model.
- **Fix:** Added `ComfyProcessManager` (Qt, no `shell=True`, no blocking wait loop; async readiness polling with real `check_engine()`; bounded/redacted logs; only stops app-owned process). UI now starts with safe args (`python main.py --listen 127.0.0.1 --port <port>`), refuses occupied port, and reports readiness only after `/system_stats` validation. Main window shutdown calls manager shutdown.
- **Evidence:** py_compile + UI smoke tests pass; no blocking `waitForStarted` in start path.

### 4) Provider registry reload could drop local fallback / mutate unsafely
- **Files:** `src/free_video_studio/infrastructure/providers/setup.py`, `src/free_video_studio/application/services.py`, `src/free_video_studio/infrastructure/providers/registry.py`
- **Problem:** setup cleared all video/image providers before rebuild; reload ordering risked losing local slideshow semantics.
- **Fix:** Load profiles first, then swap only ComfyUI-backed providers; preserve local providers. Added `configured_modes()` vs `supported_modes()` (READY-only) to avoid gating on unverified providers.
- **Evidence:** existing tests + new tests pass (168 total).

### 5) Environment warning was NVIDIA-specific
- **File:** `src/free_video_studio/application/environment.py`
- **Problem:** Warning said "Không phát hiện GPU NVIDIA..." even on Intel/AMD systems.
- **Fix:** Vendor-aware warnings (Intel/AMD/unknown) and note that torch probe in app Python is informational (ComfyUI may use separate env).

## Not fixed / blocked (needs real ComfyUI/model/runtime)
- No ComfyUI install/runtime detected on this machine; cannot verify real `/system_stats` READY state.
- No verified workflow profiles/models present; cannot validate graph/model compatibility.
- No NVIDIA/ROCm-capable GPU for practical local video AI; cannot run real AI generation.
- VieNeu runtime/model not installed; cannot run real TTS synthesis.
- Full Setup Wizard / Model Manager / Workflow Manager UI (P3) not fully implemented in this pass; only safe groundwork added.
