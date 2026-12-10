#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$SCRIPT_DIR/Free_AI_Video_Studio_OpenCode_Kit"
APP_RUNNER="$APP_DIR/scripts/run.sh"

if [[ ! -x "$APP_RUNNER" ]]; then
  echo "Không tìm thấy script chạy ứng dụng: $APP_RUNNER" >&2
  exit 1
fi

if [[ ! -x "$APP_DIR/.venv/bin/python" ]]; then
  echo "Môi trường Python của ứng dụng chưa sẵn sàng hoặc đã hỏng." >&2
  echo "Để tạo lại môi trường, chạy: $APP_DIR/scripts/dev_setup.sh" >&2
  exit 1
fi

exec "$APP_RUNNER" "$@"
