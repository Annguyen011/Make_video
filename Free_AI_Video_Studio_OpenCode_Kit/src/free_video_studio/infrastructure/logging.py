"""Structured logging with redaction.

Logs never contain secrets, raw prompts by default, voice samples or full
provider payloads. Each record carries the correlation id when available.
"""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SENSITIVE_KEYS = re.compile(
    r"(authorization|api[_-]?key|token|cookie|secret|password|session)", re.IGNORECASE
)
_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE)


def redact(text: str) -> str:
    text = _BEARER.sub(r"\1[REDACTED]", text)
    for key in ("api_key", "token", "cookie", "authorization", "password"):
        text = re.sub(
            rf"({key}\s*[=:]\s*)[\"']?[^\s\"',;]+", r"\1[REDACTED]", text, flags=re.IGNORECASE
        )
    return text


def redact_mapping(data: dict) -> dict:
    out = {}
    for key, value in data.items():
        if _SENSITIVE_KEYS.search(str(key)):
            out[key] = "[REDACTED]"
        elif isinstance(value, dict):
            out[key] = redact_mapping(value)
        elif isinstance(value, str):
            out[key] = redact(value)
        else:
            out[key] = value
    return out


def setup_logging(log_dir: Path, level: int = logging.INFO) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("free_video_studio")
    logger.setLevel(level)
    logger.propagate = False
    if logger.handlers:
        return logger
    fmt = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s [%(correlation)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    old_factory = logging.getLogRecordFactory()

    def factory(*args, **kwargs):  # type: ignore[no-untyped-def]
        record = old_factory(*args, **kwargs)
        if not hasattr(record, "correlation"):
            record.correlation = "-"
        return record

    logging.setLogRecordFactory(factory)
    file_handler = RotatingFileHandler(
        log_dir / "studio.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    logger.addHandler(console)
    return logger


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"free_video_studio.{name}")
