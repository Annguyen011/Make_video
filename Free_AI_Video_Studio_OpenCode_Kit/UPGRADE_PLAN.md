# UPGRADE_PLAN.md — Make_video Studio Major Architecture & UI/UX Upgrade

## Status
- Phase 1: Repository audit — COMPLETE
- Phase 2: Voicebox runtime/startup fixes — IN PROGRESS
- Phase 3: Centralized service lifecycle — PENDING
- Phase 4: VS Code-inspired UI shell — PENDING
- Phase 5: Voice Studio redesign — PENDING
- Phase 6: Explorer, tabs, Inspector, bottom panels — PENDING
- Phase 7: Remaining pages — PENDING
- Phase 8: Performance & regressions — PENDING
- Phase 9: Fedora testing — PENDING
- Phase 10: Packaging & docs — PENDING

## Root Cause (Voicebox startup failure)
1. **Port mismatch**: Voicebox backend `main.py` defaults to port 8000; Make_video config uses 17493. `voice_page.py` starts Voicebox without `--port`, so it binds 8000 while provider connects to 17493 → connection refused.
2. **Incomplete install check**: `VoiceboxManager.is_installed` only checks for Python exe + `backend/main.py`, not required packages (torch, fastapi, uvicorn, etc.).
3. **No automatic startup**: Voicebox lifecycle only in `voice_page.py` with manual buttons; not started on app launch.
4. **No centralized lifecycle**: Voicebox not integrated into `app.py` bootstrap.
5. **Language mapping bug**: `voicebox.py` maps `vi-VN` locale to `"en"` in payload, silently dropping Vietnamese support.

## Architecture Changes (planned)
- `application/voicebox_service.py` — centralized Voicebox lifecycle service with states
- `application/voicebox_installer.py` — dependency verification, install/repair
- `ui/app.py` — auto-start Voicebox async on launch, shutdown on exit
- `ui/main_window.py` — VS Code-inspired shell (activity bar, tabs, docks, status bar)
- `ui/design_system/` — VS Code Dark Modern tokens + reusable components
- `ui/pages/voice_studio.py` — integrated Voice Studio replacing voice_page.py

## Modified Files (so far)
- `application/voicebox_manager.py` — added `ensure_running()`, fixed stop() indentation
- `ui/pages/voice_page.py` — auto-ensure Voicebox on show, auto-start before preview/clone

## Test Results
- All 162 unit tests pass before changes
- Voicebox backend NOT actually installed/tested (no torch, no network for model downloads)

## Remaining Limitations
- Voicebox backend dependencies (torch, transformers, etc.) not installed in `.venv`
- Real Voicebox integration test not possible without network/model downloads
- Full VS Code redesign is a large multi-phase effort
