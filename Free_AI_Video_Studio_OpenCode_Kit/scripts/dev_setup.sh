#!/usr/bin/env bash
# Dev setup: create the virtualenv and install the app with test tools.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -z "${PYTHON:-}" && -d "${HOME:-}/.local/share/uv/python" ]]; then
  for candidate in "$HOME"/.local/share/uv/python/cpython-3.12.*/bin/python3.12; do
    if [[ -x "$candidate" ]]; then
      PYTHON="$candidate"
      break
    fi
  done
fi

if [[ -z "${PYTHON:-}" ]]; then
  for candidate in python3.12 python3.11 python3.13 python3.14; do
    if command -v "$candidate" >/dev/null 2>&1; then
      PYTHON="$candidate"
      break
    fi
  done
fi

if [[ -z "${PYTHON:-}" ]]; then
  echo "Không tìm thấy Python 3.11–3.14. Hãy cài Python 3.11 hoặc 3.12 rồi chạy lại." >&2
  exit 1
fi

if ! "$PYTHON" -c 'import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] < (3, 15) else 1)'; then
  echo "Python phải thuộc phiên bản 3.11–3.14: $PYTHON" >&2
  exit 1
fi

if [[ -e .venv && ! -x .venv/bin/python ]]; then
  backup=".venv-broken-$(date +%Y%m%d-%H%M%S)"
  if [[ -e "$backup" ]]; then
    echo "Không thể giữ môi trường lỗi vì đường dẫn đã tồn tại: $backup" >&2
    exit 1
  fi
  mv -- .venv "$backup"
  echo "Môi trường lỗi được giữ lại tại $backup."
fi

"$PYTHON" -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[dev]"
echo "OK. Chạy: scripts/run.sh"
