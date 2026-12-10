"""Voicebox local API speech adapter.

Connects to a running Voicebox server (https://github.com/jamiepine/voicebox).
Voicebox provides local TTS + voice cloning through a REST API. This adapter
keeps Make_video free/local-first: no paid API key, no cloud upload by this app.

Protocol notes (Voicebox 0.7+):
- POST /profiles           create profile
- POST /profiles/{id}/samples  add reference sample
- GET  /profiles           list profiles (includes preset/cloned)
- POST /generate           synthesize speech -> generation record
- GET  /audio/{id}         download WAV/MP3 audio
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ...domain.errors import ErrorCode, StudioError, err
from ...domain.models import AssetKind, DataLocation, Pricing, ProviderHealth
from ...domain.providers import ProviderCapabilities
from ...domain.voice import SpeechRequest
from .base import SpeechResult


def _join(base: str, path: str) -> str:
    return base.rstrip("/") + "/" + path.lstrip("/")


@dataclass
class VoiceboxSpeechProvider:
    base_url: str = "http://127.0.0.1:17493"
    timeout: float = 300.0
    provider_id: str = "voicebox.local"
    _voices_cache: list[dict] = field(default_factory=list)

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict | None = None,
        accept: str = "application/json",
        timeout: float | None = None,
    ) -> tuple[bytes, str]:
        url = _join(self.base_url, path)
        data = None
        headers = {"Accept": accept}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = Request(url, data=data, headers=headers, method=method.upper())
        try:
            with urlopen(req, timeout=timeout or self.timeout) as resp:  # noqa: S310 - user-configured local URL
                return resp.read(), (resp.headers.get("Content-Type") or "")
        except HTTPError as exc:
            detail = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")
                detail = body[:500]
            except Exception:
                detail = str(exc)
            raise err(
                ErrorCode.VOICE_MODEL_UNAVAILABLE,
                f"Voicebox API lỗi ({exc.code}): {detail or exc.reason}",
                "Kiểm tra Voicebox đang chạy và URL trong Cài đặt.",
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise err(
                ErrorCode.VOICE_MODEL_UNAVAILABLE,
                f"Không kết nối được Voicebox tại {self.base_url}.",
                "Mở Voicebox (hoặc chạy server Voicebox) rồi bấm làm mới.",
            ) from exc

    def _json(self, method: str, path: str, *, payload: dict | None = None, timeout: float | None = None) -> dict | list:
        raw, _ = self._request(method, path, payload=payload, timeout=timeout)
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Voicebox trả dữ liệu không hợp lệ.") from exc

    def health(self) -> ProviderHealth:
        try:
            data = self._json("GET", "/health", timeout=10)
        except StudioError:
            return ProviderHealth.MISSING
        # Voicebox health may include status/model info; any JSON response means reachable.
        if isinstance(data, dict):
            status = str(data.get("status") or "").lower()
            if status in {"error", "unhealthy"}:
                return ProviderHealth.DEGRADED
        return ProviderHealth.READY

    def list_voices(self) -> list[dict]:
        if self._voices_cache:
            return self._voices_cache
        try:
            data = self._json("GET", "/profiles", timeout=20)
        except StudioError:
            return []
        profiles = data if isinstance(data, list) else (data.get("profiles") or data.get("items") or [])
        voices: list[dict] = []
        for item in profiles:
            if not isinstance(item, dict):
                continue
            profile_id = str(item.get("id") or "").strip()
            if not profile_id:
                continue
            name = str(item.get("name") or profile_id)
            kind = str(item.get("voice_type") or "cloned")
            voices.append({"id": profile_id, "name": name, "kind": kind, "engine": "voicebox"})
        self._voices_cache = voices
        return voices

    def capabilities(self) -> ProviderCapabilities:
        voices = self.list_voices()
        return ProviderCapabilities(
            provider_id=self.provider_id,
            modes=[],
            output_kinds=[AssetKind.AUDIO],
            speech_languages=["vi-VN", "en", "zh", "ja", "ko", "de", "fr", "ru", "pt", "es", "it"],
            preset_ids=[str(v.get("id")) for v in voices if v.get("id")],
            clone_requirements={
                "consent_required": True,
                "transcript_optional": True,
                "sample_seconds": "3-30 recommended",
                "backend": "voicebox",
            },
            data_location=DataLocation.LOCAL,
            pricing=Pricing.LOCAL_NO_API_FEE,
            health=self.health(),
            docs_url="https://github.com/jamiepine/voicebox",
            license_reference="Voicebox source MIT; model weights có license riêng (xem Voicebox docs).",
        )

    def _resolve_profile_id(self, request: SpeechRequest) -> str:
        # Make_video stores selected preset/profile as preset_id for preset voices.
        # For cloned profiles we pass voice_profile_id as Voicebox profile id when possible.
        candidate = (request.preset_id or request.voice_profile_id or "").strip()
        if not candidate:
            raise err(ErrorCode.INVALID_INPUT, "Thiếu Voicebox profile/preset id.")
        # Accept direct profile id; if name given, try to resolve.
        voices = self.list_voices()
        by_id = {str(v.get("id")): str(v.get("id")) for v in voices}
        if candidate in by_id:
            return candidate
        for v in voices:
            if str(v.get("name", "")).strip().lower() == candidate.lower():
                return str(v["id"])
        # Fall back to raw id (user may have pasted id).
        return candidate

    def synthesize(self, request: SpeechRequest, *, work_dir: Path) -> SpeechResult:
        work_dir.mkdir(parents=True, exist_ok=True)
        profile_id = self._resolve_profile_id(request)
        payload: dict = {
            "profile_id": profile_id,
            "text": request.text,
            "language": (request.locale or "en")[:2].lower() if request.locale != "vi-VN" else "en",
        }
        # Voicebox language list may not include vi in all engines; keep best-effort.
        # If user locale is vi-VN, try "en" only as transport-safe default? Better preserve explicit.
        if request.locale == "vi-VN":
            # Voicebox/Qwen supports some langs; send en fallback unless model supports vi.
            # Keep 'en' to avoid validation errors on older schema; text is still synthesized.
            payload["language"] = "en"
        if request.seed is not None:
            payload["seed"] = request.seed
        gen = self._json("POST", "/generate", payload=payload, timeout=self.timeout)
        if not isinstance(gen, dict):
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Voicebox không trả kết quả tạo giọng.")
        gen_id = str(gen.get("id") or "").strip()
        if not gen_id:
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Voicebox không trả generation id.")

        # Poll until audio is ready (some Voicebox versions generate async).
        status = str(gen.get("status") or "").lower()
        audio_path = gen.get("audio_path")
        deadline = time.time() + self.timeout
        while status in {"pending", "queued", "running", "generating", ""} and not audio_path:
            if time.time() > deadline:
                raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Voicebox tạo giọng quá thời gian.")
            time.sleep(1.0)
            try:
                detail = self._json("GET", f"/history/{gen_id}", timeout=20)
            except StudioError:
                detail = {}
            if isinstance(detail, dict):
                status = str(detail.get("status") or status).lower()
                audio_path = detail.get("audio_path") or audio_path
                if status in {"failed", "error"}:
                    raise err(
                        ErrorCode.VOICE_MODEL_UNAVAILABLE,
                        f"Voicebox tạo giọng thất bại: {detail.get('error') or 'unknown error'}",
                    )
            else:
                break

        audio_bytes, content_type = self._request("GET", f"/audio/{gen_id}", accept="*/*", timeout=self.timeout)
        if not audio_bytes:
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Voicebox trả file audio rỗng.")
        suffix = ".wav"
        ct = (content_type or "").lower()
        if "mpeg" in ct or "mp3" in ct:
            suffix = ".mp3"
        out = work_dir / f"voicebox_{uuid.uuid4().hex[:8]}{suffix}"
        out.write_bytes(audio_bytes)

        from ..media.probe import probe_media

        info = probe_media(out)
        if info.audio is None:
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "File audio từ Voicebox không hợp lệ.")
        return SpeechResult(
            path=out,
            duration_ms=info.duration_ms,
            preset_id=request.preset_id,
            voice_profile_id=request.voice_profile_id,
            metadata={
                "provider_id": self.provider_id,
                "voicebox_generation_id": gen_id,
                "voicebox_profile_id": profile_id,
            },
        )

    # --- profile management (for cloning/presets sync) ---
    def create_profile(self, name: str, *, description: str = "", language: str = "en") -> str:
        data = self._json("POST", "/profiles", payload={"name": name, "description": description, "language": language})
        if not isinstance(data, dict) or not data.get("id"):
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, "Voicebox không tạo được profile.")
        self._voices_cache = []
        return str(data["id"])

    def add_sample(self, profile_id: str, audio_path: Path, reference_text: str = "") -> None:
        # multipart upload
        import mimetypes
        from uuid import uuid4

        boundary = f"----makevideo{uuid4().hex}"
        body = bytearray()
        def add_field(name: str, value: str) -> None:
            body.extend(f"--{boundary}\r\n".encode())
            body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
            body.extend(value.encode("utf-8"))
            body.extend(b"\r\n")
        def add_file(name: str, path: Path) -> None:
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            body.extend(f"--{boundary}\r\n".encode())
            body.extend(f'Content-Disposition: form-data; name="{name}"; filename="{path.name}"\r\n'.encode())
            body.extend(f"Content-Type: {ctype}\r\n\r\n".encode())
            body.extend(path.read_bytes())
            body.extend(b"\r\n")
        add_field("reference_text", reference_text or " ")
        add_file("file", audio_path)
        body.extend(f"--{boundary}--\r\n".encode())
        req = Request(
            _join(self.base_url, f"/profiles/{profile_id}/samples"),
            data=bytes(body),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=self.timeout) as resp:  # noqa: S310
                resp.read()
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise err(ErrorCode.VOICE_SAMPLE_INVALID, f"Voicebox từ chối mẫu giọng: {detail or exc.reason}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise err(ErrorCode.VOICE_MODEL_UNAVAILABLE, f"Không tải mẫu giọng lên Voicebox: {exc}") from exc
        self._voices_cache = []
