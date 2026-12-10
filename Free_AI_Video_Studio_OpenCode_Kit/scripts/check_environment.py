"""Environment diagnostics CLI: ``python scripts/check_environment.py``."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from free_video_studio.application.environment import check_environment  # noqa: E402
from free_video_studio.config import AppConfig  # noqa: E402


def main() -> int:
    config = AppConfig.from_env()
    report = check_environment(config)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    return 0 if report.can_compose else 1


if __name__ == "__main__":
    raise SystemExit(main())
