#!/usr/bin/env bash
# Run the desktop app from the local virtualenv.
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python -m free_video_studio "$@"
