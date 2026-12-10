#!/usr/bin/env bash
# Run the desktop app from the local virtualenv.
set -euo pipefail
cd "$(dirname "$0")/.."

# Stable defaults for this local-first app (can be overridden by user env).
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-4}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-4}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export HF_HUB_DISABLE_TELEMETRY="${HF_HUB_DISABLE_TELEMETRY:-1}"
export PYTHONUNBUFFERED="${PYTHONUNBUFFERED:-1}"

exec .venv/bin/python -m free_video_studio "$@"
