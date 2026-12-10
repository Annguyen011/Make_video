"""VieNeu-TTS adapter: separate speech runtime over a JSONL subprocess protocol.

The app never imports torch/vieneu into the GUI process. The upstream SDK API can
change, so the wrapper script (``scripts/vieneu_worker.py``) is what talks to the
SDK; this adapter only speaks the project-owned protocol:

  request  {"request_id": str, "operation": str, "payload": {...}}
  response {"request_id": str, "status": "ok"|"error", "artifacts": {...}, "error": {...}}

One short-lived child process per operation keeps cancellation and timeouts
simple and cannot leak GPU memory into the desktop app.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from ...domain.errors import ErrorCode, StudioError, err
from ...domain.models import (
    AssetKind,
    DataLocation,
    Pricing,
    ProviderHealth,
)
from ...domain.providers import ProviderCapabilities
from ...domain.voice import SpeechRequest
from .base import SpeechResult

PROTOCOL_VERSION = 1


@dataclass
class VieNeuSpeechProvider:
    command: str
    mode: str = "v3turbo"
    timeout: float = 600.0
    provider_id: str = "vieneu.local"
    _voices_cache: list[dict] = field(default_factory=list)

    def _argv(self) -> list[str]:
        return shlex.split(self.command)

    def _call(self, operation: str, payload: dict, *, timeout: float | None = None) -> dict:
        request_id = uuid.uuid4().hex
        message = json.dumps(
            {"request_id": request_id, "operation": operation, "payload": payload},
            ensure_ascii=False,
        )
        try:
            proc = subprocess.run(
                self._argv(),
                input=message + "\n",
                capture_output=True,
                text=True,
                timeout=timeout or self.timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise err(
                ErrorCode.VOICE_MODEL_UNAVAILABLE,
                "Không tìm thấy runtime giọng đọc VieNeu.",
                "Cấu hình lệnh runtime trong Cài đặt.",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise err(
                ErrorCode.VOICE_MODEL_UNAVAILABLE,
                "Runtime giọng đọc quá thời gian.",
                "Kiểm tra máy/CPU hoặc giảm độ dài văn bản.",
            ) from exc
        line = (proc.stdout or "").strip().splitlines()
        if not line:
            raise err(
                ErrorCode.VOICE_MODEL_UNAVAILABLE,
                f"Runtime giọng đọc không trả kết quả (exit {proc.returncode}).",
            )
        try:
            response = json.loads(line[-1])
        except json.JSONDecodeError as exc:
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Runtime trả JSON không hợp lệ.") from exc
        if response.get("request_id") != request_id:
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Runtime trả sai request_id.")
        if response.get("status") != "ok":
            error = response.get("error") or {}
            raise StudioError(
                code=ErrorCode.VOICE_MODEL_UNAVAILABLE,
                message_vi=str(error.get("message", "Runtime giọng đọc báo lỗi.")),
                next_action=str(error.get("next_action", "Kiểm tra log runtime.")),
            )
        return response.get("artifacts") or {}

    # -- provider contract ---------------------------------------------
    def health(self) -> ProviderHealth:
        try:
            self._call("health", {}, timeout=30)
        except StudioError:
            return ProviderHealth.MISSING
        return ProviderHealth.READY

    def list_voices(self) -> list[dict]:
        if self._voices_cache:
            return self._voices_cache
        try:
            artifacts = self._call("list_voices", {}, timeout=60)
        except StudioError:
            return []
        voices = artifacts.get("voices") or []
        self._voices_cache = [v for v in voices if isinstance(v, dict)]
        return self._voices_cache

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id=self.provider_id,
            modes=[],
            output_kinds=[AssetKind.AUDIO],
            speech_languages=["vi-VN"],
            preset_ids=[str(v.get("id")) for v in self.list_voices() if v.get("id")],
            clone_requirements={
                "consent_required": True,
                "transcript_optional": True,
                "sample_seconds": "3-8 recommended",
            },
            data_location=DataLocation.LOCAL,
            pricing=Pricing.LOCAL_NO_API_FEE,
            health=self.health(),
            docs_url="https://github.com/pnnbao97/VieNeu-TTS",
            license_reference="Xem license model/preset tại repo chính thức; không mặc định quyền thương mại.",
        )

    def synthesize(self, request: SpeechRequest, *, work_dir: Path) -> SpeechResult:
        work_dir.mkdir(parents=True, exist_ok=True)
        output = work_dir / f"speech_{uuid.uuid4().hex[:8]}.wav"
        payload = {
            "protocol_version": PROTOCOL_VERSION,
            "mode": self.mode,
            "text": request.text,
            "locale": request.locale,
            "preset_id": request.preset_id,
            "voice_profile_id": request.voice_profile_id,
            "reference_asset_path": request.reference_asset_id,
            "transcript": request.transcript,
            "seed": request.seed,
            "rate": request.rate,
            "output_path": str(output),
        }
        artifacts = self._call("synthesize", payload)
        produced = Path(str(artifacts.get("audio_path") or output))
        if not produced.is_file() or produced.stat().st_size == 0:
            raise err(
                ErrorCode.VOICE_MODEL_UNAVAILABLE,
                "Runtime không tạo được tệp WAV hợp lệ.",
            )
        from ..media.probe import probe_media

        info = probe_media(produced)
        if info.audio is None:
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Tệp giọng đọc không có audio hợp lệ.")
        return SpeechResult(
            path=produced,
            duration_ms=info.duration_ms,
            preset_id=request.preset_id,
            voice_profile_id=request.voice_profile_id,
            metadata={"provider_id": self.provider_id, "mode": self.mode},
        )

    def shutdown(self) -> None:
        """One-shot runtime: nothing persistent to stop."""
        return None
