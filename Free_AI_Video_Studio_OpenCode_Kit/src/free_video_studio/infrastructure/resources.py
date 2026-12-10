"""Locate bundled resources in dev and frozen (PyInstaller) builds."""

from __future__ import annotations

import sys
from pathlib import Path


def resource_root() -> Path:
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", None)
        return Path(base) if base else Path(sys.executable).resolve().parent
    # src/free_video_studio/infrastructure/resources.py -> project root
    return Path(__file__).resolve().parents[3]
