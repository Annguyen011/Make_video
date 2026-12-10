"""ffprobe-based media inspection.

Extension never decides validity: the actual streams are probed and finite,
positive values are required before a file is trusted.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from ...domain.errors import ErrorCode, StudioError, err


@dataclass(frozen=True)
class StreamInfo:
    index: int
    codec_type: str
    codec_name: str | None
    width: int | None = None
    height: int | None = None
    fps: Fraction | None = None
    duration_s: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    rotation: int | None = None


@dataclass(frozen=True)
class MediaInfo:
    path: Path
    format_name: str
    duration_ms: int
    size_bytes: int
    streams: tuple[StreamInfo, ...] = field(default_factory=tuple)

    @property
    def video_streams(self) -> tuple[StreamInfo, ...]:
        return tuple(s for s in self.streams if s.codec_type == "video" and s.width)

    @property
    def audio_streams(self) -> tuple[StreamInfo, ...]:
        return tuple(s for s in self.streams if s.codec_type == "audio")

    @property
    def video(self) -> StreamInfo | None:
        streams = self.video_streams
        return streams[0] if streams else None

    @property
    def audio(self) -> StreamInfo | None:
        streams = self.audio_streams
        return streams[0] if streams else None

    @property
    def width(self) -> int:
        return self.video.width if self.video and self.video.width else 0

    @property
    def height(self) -> int:
        return self.video.height if self.video and self.video.height else 0

    def to_dict(self) -> dict:
        return {
            "format": self.format_name,
            "duration_ms": self.duration_ms,
            "size_bytes": self.size_bytes,
            "video_streams": len(self.video_streams),
            "audio_streams": len(self.audio_streams),
            "width": self.width,
            "height": self.height,
            "fps": str(self.video.fps) if self.video and self.video.fps else None,
        }


def _fraction(raw: str | None) -> Fraction | None:
    if not raw or raw in {"0/0", "N/A"}:
        return None
    try:
        value = Fraction(raw)
    except (ValueError, ZeroDivisionError):
        return None
    return value if value > 0 else None


def _float(raw: object) -> float | None:
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return value if value == value and value > 0 else None


def ffprobe_path(setting: str = "ffprobe") -> str:
    exe = shutil.which(setting)
    if not exe:
        raise err(
            ErrorCode.FFMPEG_NOT_FOUND,
            "Không tìm thấy ffprobe.",
            "Cài FFmpeg hoặc trỏ đường dẫn ffprobe trong Cài đặt.",
        )
    return exe


def probe_media(path: Path | str, *, ffprobe: str = "ffprobe", timeout: int = 60) -> MediaInfo:
    path = Path(path)
    if not path.is_file():
        raise err(ErrorCode.FILE_MISSING, f"Tệp không tồn tại: {path.name}")
    exe = ffprobe_path(ffprobe)
    cmd = [
        exe,
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(path),
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise err(ErrorCode.MEDIA_INVALID, "ffprobe quá thời gian.", "Kiểm tra lại tệp.") from exc
    if proc.returncode != 0:
        raise err(
            ErrorCode.MEDIA_INVALID,
            f"Tệp media không hợp lệ: {proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else 'ffprobe lỗi'}",
            "Chọn tệp video/audio khác.",
        )
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise err(ErrorCode.MEDIA_INVALID, "ffprobe trả về JSON không hợp lệ.") from exc

    streams: list[StreamInfo] = []
    for s in data.get("streams", []):
        tags = s.get("tags") or {}
        rotation = None
        try:
            rotation = int(tags.get("rotate")) if tags.get("rotate") is not None else None
        except (TypeError, ValueError):
            rotation = None
        side = (s.get("side_data_list") or [{}])[0]
        if rotation is None and side.get("rotation") is not None:
            try:
                rotation = int(float(side["rotation"]))
            except (TypeError, ValueError):
                rotation = None
        streams.append(
            StreamInfo(
                index=int(s.get("index", 0)),
                codec_type=str(s.get("codec_type", "")),
                codec_name=s.get("codec_name"),
                width=int(s["width"]) if s.get("width") else None,
                height=int(s["height"]) if s.get("height") else None,
                fps=_fraction(s.get("avg_frame_rate")) or _fraction(s.get("r_frame_rate")),
                duration_s=_float(s.get("duration")),
                sample_rate=int(s["sample_rate"]) if s.get("sample_rate") else None,
                channels=int(s["channels"]) if s.get("channels") else None,
                rotation=rotation,
            )
        )

    fmt = data.get("format") or {}
    duration_s = _float(fmt.get("duration"))
    if duration_s is None:
        durations = [s.duration_s for s in streams if s.duration_s]
        duration_s = max(durations) if durations else None
    if duration_s is None:
        raise err(
            ErrorCode.MEDIA_INVALID,
            "Không xác định được thời lượng tệp media.",
            "Kiểm tra lại tệp bằng trình phát khác.",
        )
    try:
        size = int(fmt.get("size")) if fmt.get("size") else path.stat().st_size
    except (TypeError, ValueError, OSError):
        size = path.stat().st_size
    return MediaInfo(
        path=path,
        format_name=str(fmt.get("format_name", "unknown")),
        duration_ms=int(round(duration_s * 1000)),
        size_bytes=size,
        streams=tuple(streams),
    )


def require_video(info: MediaInfo) -> StreamInfo:
    if info.video is None:
        raise err(ErrorCode.MEDIA_INVALID, "Tệp không có luồng video hợp lệ.")
    return info.video


def require_audio(info: MediaInfo) -> StreamInfo:
    if info.audio is None:
        raise err(ErrorCode.MEDIA_INVALID, "Tệp không có luồng audio hợp lệ.")
    return info.audio


def verify_decodable(path: Path, *, ffmpeg: str = "ffmpeg", timeout: int = 300) -> None:
    """Full decode check (small files / final outputs)."""
    exe = shutil.which(ffmpeg)
    if not exe:
        raise err(ErrorCode.FFMPEG_NOT_FOUND, "Không tìm thấy FFmpeg.")
    proc = subprocess.run(
        [exe, "-v", "error", "-nostdin", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0 or proc.stderr.strip():
        raise StudioError(
            code=ErrorCode.MEDIA_INVALID,
            message_vi="Tệp media không giải mã được hoặc bị hỏng.",
            details={"stderr_tail": proc.stderr.strip().splitlines()[-3:]},
        )
