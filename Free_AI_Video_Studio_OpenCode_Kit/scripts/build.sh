#!/usr/bin/env bash
# Build an onedir desktop bundle with PyInstaller.
# NOT executed/verified on this machine yet (see IMPLEMENTATION_STATUS V335).
set -euo pipefail
cd "$(dirname "$0")/.."
if ! .venv/bin/python -c "import PyInstaller" 2>/dev/null; then
  echo "PyInstaller chưa cài. Cài: .venv/bin/pip install pyinstaller" >&2
  exit 2
fi
.venv/bin/pyinstaller \
  --noconfirm --clean --windowed --onedir \
  --name free-ai-video-studio \
  --paths src \
  --add-data "alembic.ini:." \
  --add-data "migrations:migrations" \
  --add-data "workflows:workflows" \
  scripts/launcher.py
echo "Xong: dist/free-ai-video-studio/ (chưa được smoke test nếu bạn chưa chạy nó)."
