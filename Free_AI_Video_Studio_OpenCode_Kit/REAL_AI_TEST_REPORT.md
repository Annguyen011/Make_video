# REAL AI TEST REPORT

- Date: 2026-04-26
- Machine: Fedora 44, x86_64 CPU, 16GB RAM, integrated graphics (no NVIDIA/ROCm), 313G disk free.
- App venv: Python 3.12.16, FFmpeg 8.1.2 present.
- Historical snapshot: this report records checks from 2026-04-26 and does not reflect later ComfyUI installation or the current Git branch. Machine-specific identifiers are redacted.

## Summary

| Test | Result | Evidence |
|---|---|---|
| ComfyUI reachable at configured URL (`http://127.0.0.1:8188`) | BLOCKED / NOT REACHABLE | `curl` to `/system_stats` and `/object_info` => connection refused; `ss` shows no 8188/8189/8190 listener; no ComfyUI process. |
| ComfyUI installed | NOT DETECTED | Searched common paths (`~/ComfyUI`, `~/src/ComfyUI`, `/opt/ComfyUI`, etc.), no `main.py` for ComfyUI found; no comfy systemd/container. |
| Workflow profiles verified | NOT READY | `workflows/` contains only `README.md`; no `profile.json`/`workflow_api.json`. |
| AI image generation (real ComfyUI) | BLOCKED_REAL_ENGINE | No reachable ComfyUI + no verified T2I workflow/model. |
| AI video generation (real ComfyUI) | BLOCKED_REAL_ENGINE | No reachable ComfyUI + no verified video workflow/model + no practical GPU. |
| TTS real synthesis (VieNeu) | BLOCKED_REAL_ENGINE | No VieNeu runtime configured/detected; torch not installed in probed env. |
| Google Flow handoff | NOT EXECUTED (manual feature) | Code path exists; no automated Flow test performed (forbidden). |
| Local FFmpeg I2V fallback (non-AI) | PASS (prior smoke) / NOT RE-RUN THIS PASS | Prior session evidence: e2e local I2V produced MP4 (`VIDEO_GEN SUCCEEDED`); unit tests pass. Not a generative-AI test. |

## Real checks performed this pass

```text
curl -sv --max-time 2 http://127.0.0.1:8188/system_stats  => Connection refused (000)
curl -sv --max-time 2 http://127.0.0.1:8188/object_info    => Connection refused (000)
ss -ltnp | egrep ':8188|:8189|:8190|:7860'                => no_comfy_ports
ps -ef | egrep comfy/main.py --listen                     => none
find common locations for ComfyUI main.py                 => none
check_environment()                                       => engine.reachable=false, can_generate_ai=false
```

## Why AI generation is blocked (actionable)

1. Install ComfyUI in a user-owned directory and create its own Python env.
2. Install PyTorch appropriate for hardware (this machine has Intel UHD 620 only; practical local video AI is unlikely).
3. Start ComfyUI on `127.0.0.1:8188` and confirm `/system_stats` returns valid JSON.
4. Place/download required models only after user confirmation/license review.
5. Add a verified workflow profile (`profile.json` + `workflow_api.json`) exported from a real successful run.
6. Re-run health check in AI Models; only then run a real T2I smoke, then a real short I2V/T2V smoke.

## PASS/FAIL declaration

- **Real AI generation:** **NO PASS** (blocked by missing ComfyUI/workflows/models/hardware).
- **No fake PASS was recorded.**
