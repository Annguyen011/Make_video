"""Entry point: ``python -m free_video_studio``."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    from .config import AppConfig
    from .ui.app import run_app

    if argv:
        sys.argv = [sys.argv[0], *argv]
    return run_app(AppConfig.from_env())


if __name__ == "__main__":
    raise SystemExit(main())
