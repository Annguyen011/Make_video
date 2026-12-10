# ENVIRONMENT REPORT — Free AI Video Studio V3

- Generated: 2026-04-26 (local machine audit, real commands)
- Workspace audited: `$REPO_ROOT` (local path redacted)
- Repo state at audit time: `git status --short` clean at repo root; last commit `241f286 Prepare Make_video project for GitHub`.
- This is a historical snapshot; it does not describe the current Git branch or the later ComfyUI installation.
- Personal home paths and machine-specific disk identifiers have been redacted.

## 1) OS / Python / venv

| Item | Evidence |
|---|---|
| OS | Fedora Linux 44 (x86_64) |
| CPU | x86_64 CPU, 4 cores / 8 threads |
| RAM | 15Gi total, ~7.9Gi available (at audit time) |
| Disk | 475G system volume, 161G used, 313G available (34% at audit time; device identifier redacted) |
| System Python | Python 3.14.8 (`/usr/bin/python3`) |
| Project venv Python | Python 3.12.16 (`.venv/bin/python` -> uv-managed cpython-3.12.16) |
| pip (venv) | pip 26.3 |
| Key packages (venv) | `free-video-studio 3.0.0` (editable), `PySide6 6.12.1`, `httpx 0.29.0`, `pydantic 2.14.4`, `SQLAlchemy 2.0.59`, `alembic 1.18.4`, `pytest 9.2.0`, `pytest-qt 4.5.0`, `pillow 12.3.0` |
| torch (venv) | **NOT INSTALLED** (`ModuleNotFoundError: No module named 'torch'`) |
| torch (system python3) | **NOT INSTALLED** |
| FFmpeg | `ffmpeg version 8.1.2` at `/usr/bin/ffmpeg` (found) |
| ffprobe | `ffprobe version 8.1.2` at `/usr/bin/ffprobe` (found) |

## 2) GPU / Hardware acceleration

| Item | Evidence |
|---|---|
| PCI display controller | Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] (rev 07) (`lspci`) |
| NVIDIA | `nvidia-smi` not found; `/proc/driver/nvidia` not present |
| AMD ROCm | `/opt/rocm` not present; `rocminfo/amd-smi/rocm-smi` not found |
| Intel GPU tools | `intel_gpu_top` not found |
| Podman/Docker | `podman` present (`/usr/bin/podman`), `docker` not found; no running ComfyUI container observed |

**Hardware verdict:** CPU + Intel UHD 620 integrated graphics only. No NVIDIA CUDA GPU detected. No AMD ROCm detected. This machine is **not suitable for practical local ComfyUI video generation** (Wan/AnimateDiff/SVD-class models); CPU-only may be technically possible for tiny workloads but is expected to be extremely slow / OOM-prone and is **NOT verified** here.

## 3) ComfyUI installation / runtime / endpoints

### 3.1 Install discovery (no assumption from connect error alone)
- Searched common locations under `$HOME` (`ComfyUI`, `comfyui`, `src/ComfyUI`, `Documents/ComfyUI`, `AI/ComfyUI`, `.local/share/ComfyUI`) and `/opt/ComfyUI` — **none found at audit time**.
- `find "$HOME" /opt /srv /mnt /media -maxdepth 4 -type f -name main.py | grep -i comfy` — **none found at audit time** (only unrelated `main.py` files).
- `find $HOME -maxdepth 4 ... python* ... | grep -i comfy` — **none found**.
- `which comfyui comfy` — not found.
- systemd user units matching comfy — none.
- podman containers — no ComfyUI container observed.

**Install verdict:** No ComfyUI installation detected in common/user-searched locations. (This is evidence-based; a non-standard location outside searched paths cannot be fully excluded, but no running service was found either.)

### 3.2 Process / port
- `ss -ltnp` ports 8188/8189/8190/7860: **no listener**.
- `ps -ef | grep comfy/main.py --listen`: **no ComfyUI process**.

### 3.3 HTTP endpoint checks (real)
- `curl -sv --max-time 2 http://127.0.0.1:8188/system_stats` => `connect failed: Connection refused` (HTTP_CODE 000). No response body.
- `curl -sv --max-time 2 http://127.0.0.1:8188/object_info` => `connect failed: Connection refused` (HTTP_CODE 000). No response body.
- Python socket connect to `127.0.0.1:8188` => `ConnectionRefusedError [Errno 111] Connection refused`.
- In-app `check_environment()` result: `engine.reachable=false`, `detail="Không kết nối được: ConnectError"`, `system_stats={}`.

**Runtime verdict:** ComfyUI is **not running/reachable** at configured default `http://127.0.0.1:8188`.

## 4) Models / workflows

| Item | Evidence |
|---|---|
| Project workflows dir | `workflows/README.md` only. **No verified workflow profiles** (`profile.json`/`workflow_api.json`) present. |
| Workspace models dir | `$HOME/.local/share/free-ai-video-studio` not present / no models found. |
| ComfyUI model dirs | No ComfyUI install found, so no model directories audited. |
| `models/` in repo | ignored by git; not present. |

**Model/workflow verdict:** No verified ComfyUI workflow profiles in repo. No local model inventory detected. AI generation cannot be considered READY.

## 5) Proxy / network env

- `no_proxy=127.0.0.1,localhost,::1`
- `NO_PROXY=127.0.0.1,localhost,::1`
- No HTTP(S)_PROXY/ALL_PROXY env vars observed in shell environment.

**Verdict:** Loopback no-proxy is present. No blocking proxy env detected.

## 6) App/runtime smoke evidence (this audit)

- `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/unit -q` => **159 passed** (22.74s) before P1-P6 code changes in this session.
- `python -m py_compile` on changed modules (from prior session state) passed.
- Real environment probe via `check_environment(AppConfig.from_env())` returned: ffmpeg/ffprobe found, engine unreachable, GPU unknown, disk OK, `can_compose=true`, `can_generate_ai=false`.

## 7) Overall readiness classification

| Capability | Status | Reason |
|---|---|---|
| FFmpeg compose/import/export | READY (tools present) | ffmpeg/ffprobe 8.1.2 found |
| Local non-AI I2V slideshow (FFmpeg Ken Burns) | READY (code+ffmpeg) | implemented; not generative AI |
| ComfyUI AI generation (T2V/I2V/V2V/...) | **NOT READY** | ComfyUI not running; no install detected; no verified workflow profiles; no compatible GPU/VRAM for practical video AI |
| VieNeu TTS | **NOT READY** | No VieNeu runtime configured/detected; no model/runtime evidence |
| Google Flow manual handoff | AVAILABLE as manual package/import flow (code) | No automation; depends on user manual Flow account/use |

## 8) Blocking issues / next actions (actionable)

1. **Install ComfyUI (manual, user-confirmed).** Recommended: clone official ComfyUI into a user-owned folder, create its own venv, install PyTorch matching hardware (CPU-only on this machine). Do NOT run as sudo; do NOT expose beyond 127.0.0.1.
2. **Start ComfyUI on loopback** (e.g. `127.0.0.1:8188`) and confirm `/system_stats` returns JSON.
3. **Add verified workflow profile(s)** (`workflows/<profile>/profile.json` + `workflow_api.json`) exported from a real successful run; include model file names/revision/license/hash/bindings.
4. **Download/place required model weights** only after user confirmation and license review; verify disk space.
5. **Hardware limitation:** Intel UHD 620 / no NVIDIA means local AI video generation is likely impractical. Consider using ComfyUI on another LAN machine you own/manage (same trust boundary) or use manual Google Flow handoff.
6. **VieNeu TTS:** install/configure a real local VieNeu runtime command and verify health before marking TTS READY.

## 9) Evidence commands used (representative)

```bash
uname -a; cat /etc/os-release
python3 --version; .venv/bin/python --version; .venv/bin/python -m pip list
ffmpeg -version; which ffmpeg ffprobe
lspci | egrep -i 'vga|3d|display'; which nvidia-smi rocminfo amd-smi rocm-smi intel_gpu_top
ss -ltnp | egrep ':8188|:8189|:8190|:7860'
ps -ef | egrep -i 'comfyui|main.py --listen|comfy'
curl -sv --max-time 2 http://127.0.0.1:8188/system_stats
curl -sv --max-time 2 http://127.0.0.1:8188/object_info
find "$HOME" /opt /srv /mnt /media -maxdepth 4 -type f -name main.py | grep -i comfy
find $HOME -maxdepth 4 -type d -name ComfyUI
.venv/bin/python -c "from free_video_studio.application.environment import check_environment; ..."
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/unit -q
```
