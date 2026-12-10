from __future__ import annotations

import sys
from pathlib import Path

import pytest

from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.voice import SpeechRequest
from free_video_studio.infrastructure.providers.vieneu import VieNeuSpeechProvider

WORKER = r'''
import json, sys, wave

request = json.loads(sys.stdin.readline())
rid = request["request_id"]
op = request["operation"]
payload = request.get("payload") or {}

def respond(status, artifacts=None, error=None):
    msg = {"request_id": rid, "status": status}
    if artifacts is not None:
        msg["artifacts"] = artifacts
    if error is not None:
        msg["error"] = error
    print(json.dumps(msg, ensure_ascii=False))

if op == "health":
    respond("ok", {"ready": True, "mode": payload.get("mode")})
elif op == "list_voices":
    respond("ok", {"voices": [{"id": "giong-nu", "language": "vi-VN"}]})
elif op == "synthesize":
    out = payload["output_path"]
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 8000)
    respond("ok", {"audio_path": out})
else:
    respond("error", error={"message": "operation không hỗ trợ"})
'''


def make_worker(tmp_path: Path, body: str = WORKER) -> Path:
    path = tmp_path / "fake_vieneu_worker.py"
    path.write_text(body, encoding="utf-8")
    return path


def provider(tmp_path: Path, body: str = WORKER) -> VieNeuSpeechProvider:
    worker = make_worker(tmp_path, body)
    return VieNeuSpeechProvider(command=f"{sys.executable} {worker}")


def test_health_and_voices(tmp_path: Path) -> None:
    p = provider(tmp_path)
    assert p.health().value == "ready"
    voices = p.list_voices()
    assert voices and voices[0]["id"] == "giong-nu"
    caps = p.capabilities()
    assert caps.pricing.value == "local_no_api_fee"
    assert "giong-nu" in caps.preset_ids


def test_synthesize_wav(tmp_path: Path) -> None:
    p = provider(tmp_path)
    request = SpeechRequest(text="Xin chào Việt Nam", engine_profile=p.provider_id, preset_id="giong-nu")
    result = p.synthesize(request, work_dir=tmp_path / "work")
    assert result.path.is_file()
    assert result.duration_ms > 0


def test_runtime_error_is_typed(tmp_path: Path) -> None:
    body = r'''
import json, sys
request = json.loads(sys.stdin.readline())
print(json.dumps({"request_id": request["request_id"], "status": "error",
                  "error": {"message": "model chưa cài", "next_action": "cài model"}}))
'''
    p = provider(tmp_path, body)
    with pytest.raises(StudioError) as exc:
        p.synthesize(
            SpeechRequest(text="a", engine_profile=p.provider_id, preset_id="x"),
            work_dir=tmp_path / "work",
        )
    assert exc.value.code == ErrorCode.VOICE_MODEL_UNAVAILABLE


def test_missing_runtime_is_unavailable(tmp_path: Path) -> None:
    p = VieNeuSpeechProvider(command=str(tmp_path / "does-not-exist"))
    assert p.health().value == "missing"
    with pytest.raises(StudioError) as exc:
        p.synthesize(
            SpeechRequest(text="a", engine_profile=p.provider_id, preset_id="x"),
            work_dir=tmp_path / "work",
        )
    assert exc.value.code == ErrorCode.VOICE_MODEL_UNAVAILABLE
