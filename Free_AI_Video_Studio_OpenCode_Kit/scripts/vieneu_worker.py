"""VieNeu-TTS worker (runs in the separate speech environment).

This script is the project-owned side of the JSONL protocol. It must run in an
environment where the pinned VieNeu SDK is installed, never inside the GUI
process. The exact upstream inference method is version-specific, so it is
configured explicitly (VIENEU_SYNTH_METHOD) after checking the installed SDK
docs instead of being guessed here.

Usage:
  VIENEU_SYNTH_METHOD=<verified method> python scripts/vieneu_worker.py

Protocol:
  stdin : {"request_id", "operation", "payload"}
  stdout: {"request_id", "status", "artifacts"} or {"request_id", "status":"error", "error":{...}}
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path


def _respond(request_id: str, status: str, artifacts: dict | None = None, error: dict | None = None) -> None:
    message = {"request_id": request_id, "status": status}
    if artifacts is not None:
        message["artifacts"] = artifacts
    if error is not None:
        message["error"] = error
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _load_engine(mode: str):
    from vieneu import Vieneu  # official SDK import documented by upstream

    return Vieneu(mode=mode)


def _handle(operation: str, payload: dict) -> dict:
    mode = payload.get("mode") or os.environ.get("VIENEU_MODE", "v3turbo")
    engine = _load_engine(mode)
    if operation == "health":
        return {
            "ready": True,
            "mode": mode,
            "methods": [m for m in dir(engine) if not m.startswith("_")][:50],
        }
    if operation == "list_voices":
        voices = getattr(engine, "voices", None) or getattr(engine, "list_voices", None)
        if callable(voices):
            voices = voices()
        result = []
        for voice in voices or []:
            if isinstance(voice, dict):
                result.append(voice)
            else:
                result.append({"id": str(voice)})
        return {"voices": result}
    if operation == "synthesize":
        method_name = os.environ.get("VIENEU_SYNTH_METHOD", "").strip()
        if not method_name:
            raise RuntimeError(
                "VIENEU_SYNTH_METHOD chưa cấu hình. Kiểm tra SDK đã cài rồi đặt tên method "
                "tổng hợp chính thức; không đoán method."
            )
        method = getattr(engine, method_name, None)
        if not callable(method):
            raise RuntimeError(f"SDK không có method '{method_name}'.")
        kwargs = {"text": payload["text"], "voice": payload.get("preset_id")}
        if payload.get("reference_asset_path"):
            kwargs["reference_audio"] = payload["reference_asset_path"]
        if payload.get("transcript"):
            kwargs["transcript"] = payload["transcript"]
        if payload.get("rate") is not None:
            kwargs["rate"] = payload["rate"]
        output = Path(payload["output_path"])
        output.parent.mkdir(parents=True, exist_ok=True)
        result = method(**{k: v for k, v in kwargs.items() if v is not None})
        if isinstance(result, (bytes, bytearray)):
            output.write_bytes(result)
        elif isinstance(result, (str, Path)) and Path(result).is_file():
            output.write_bytes(Path(result).read_bytes())
        elif hasattr(result, "save"):
            result.save(str(output))
        else:
            raise RuntimeError("Không nhận diện được kiểu kết quả âm thanh của SDK.")
        return {"audio_path": str(output)}
    raise RuntimeError(f"Operation không hỗ trợ: {operation}")


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        request_id = ""
        try:
            request = json.loads(line)
            request_id = request.get("request_id", "")
            artifacts = _handle(request.get("operation", ""), request.get("payload") or {})
            _respond(request_id, "ok", artifacts=artifacts)
        except Exception as exc:  # noqa: BLE001 - reported through the protocol
            _respond(
                request_id,
                "error",
                error={
                    "code": "VOICE_MODEL_UNAVAILABLE",
                    "message": f"{exc.__class__.__name__}: {exc}",
                    "next_action": "Kiểm tra SDK/model VieNeu và log runtime.",
                },
            )
            traceback.print_exc(file=sys.stderr)
        if os.environ.get("VIENEU_ONESHOT", "1") == "1":
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
