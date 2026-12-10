#!/usr/bin/env bash
# Tối ưu chạy Make_video (ổn định/nhanh hơn trên máy yếu, không GPU)
export FREE_VIDEO_STUDIO_WORKSPACE="${FREE_VIDEO_STUDIO_WORKSPACE:-$HOME/.local/share/free-ai-video-studio}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-4}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-4}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export HF_HUB_DISABLE_TELEMETRY="${HF_HUB_DISABLE_TELEMETRY:-1}"
# Voicebox local
export VOICEBOX_URL="${VOICEBOX_URL:-http://127.0.0.1:17493}"
# Giảm rủi ro xung đột port
export UVICORN_PORT="${UVICORN_PORT:-17493}"
exec "$(dirname "$0")/run.sh" "$@"
