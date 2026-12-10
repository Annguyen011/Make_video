"""FFmpeg media engine.

All calls use an argv list with ``shell=False``, bounded timeouts and output to
a temporary ``.part`` file that is only renamed after ffprobe verification.
Raw prompts never enter filter expressions or shell strings.
"""

from __future__ import annotations

import os
import random
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ...domain.errors import ErrorCode, StudioError, err
from .probe import MediaInfo, probe_media, require_video, verify_decodable


@dataclass(frozen=True)
class FFmpegCapabilities:
    version: str
    has_libx264: bool
    has_aac: bool
    filters: frozenset[str]

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "libx264": self.has_libx264,
            "aac": self.has_aac,
            "filter_count": len(self.filters),
        }


@dataclass(frozen=True)
class RunResult:
    returncode: int
    stdout: str
    stderr: str


def ffmpeg_exe(setting: str = "ffmpeg") -> str:
    exe = shutil.which(setting)
    if not exe:
        raise err(
            ErrorCode.FFMPEG_NOT_FOUND,
            "Không tìm thấy FFmpeg.",
            "Cài FFmpeg hoặc trỏ đường dẫn trong Cài đặt.",
        )
    return exe


def probe_capabilities(ffmpeg: str = "ffmpeg") -> FFmpegCapabilities:
    exe = ffmpeg_exe(ffmpeg)
    version = subprocess.run(
        [exe, "-version"], capture_output=True, text=True, timeout=30, check=False
    ).stdout.splitlines()[0]
    encoders = subprocess.run(
        [exe, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30, check=False
    ).stdout
    filters_out = subprocess.run(
        [exe, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30, check=False
    ).stdout
    filters = set()
    for line in filters_out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.strip().startswith("Filters:"):
            filters.add(parts[1])
    return FFmpegCapabilities(
        version=version.strip(),
        has_libx264="libx264" in encoders,
        has_aac=" aac " in f" {encoders} ",
        filters=frozenset(filters),
    )


def run_ffmpeg(
    args: list[str],
    *,
    ffmpeg: str = "ffmpeg",
    timeout: int = 1800,
    cwd: Path | None = None,
) -> RunResult:
    exe = ffmpeg_exe(ffmpeg)
    cmd = [exe, "-hide_banner", "-nostdin", "-y", *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            cwd=str(cwd) if cwd else None,
        )
    except subprocess.TimeoutExpired as exc:
        raise err(
            ErrorCode.RENDER_FAILED,
            "FFmpeg vượt quá thời gian cho phép.",
            "Giảm độ dài/độ phân giải hoặc tăng timeout.",
        ) from exc
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-6:])
        raise StudioError(
            code=ErrorCode.RENDER_FAILED,
            message_vi="FFmpeg xử lý thất bại.",
            next_action="Kiểm tra định dạng tệp và dung lượng đĩa.",
            details={"stderr_tail": tail},
        )
    return RunResult(proc.returncode, proc.stdout, proc.stderr)


def _render(
    dst: Path,
    args: list[str],
    *,
    ffmpeg: str,
    timeout: int,
    min_bytes: int = 1,
) -> Path:
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(f".{dst.stem}.{os.getpid()}.part{dst.suffix}")
    final_args = [str(part) if a == "__OUTPUT__" else a for a in args]
    try:
        run_ffmpeg(final_args, ffmpeg=ffmpeg, timeout=timeout)
        if not part.is_file() or part.stat().st_size < min_bytes:
            raise err(ErrorCode.RENDER_FAILED, "FFmpeg không tạo được tệp đầu ra.")
        os.replace(part, dst)
    except BaseException:
        try:
            part.unlink()
        except OSError:
            pass
        raise
    return dst


def _even(value: int) -> int:
    return value if value % 2 == 0 else value - 1


def normalize_video(
    src: Path,
    dst: Path,
    *,
    width: int,
    height: int,
    fps: int = 30,
    fit: str = "pad",
    ffmpeg: str = "ffmpeg",
    timeout: int = 1800,
    strip_audio: bool = True,
) -> Path:
    """Scale/pad (or crop) to an exact canvas, CFR, yuv420p H.264."""
    width, height = _even(width), _even(height)
    if fit == "crop":
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps={fps},format=yuv420p"
        )
    else:
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p"
        )
    args = [
        "-i",
        str(src),
        "-map",
        "0:v:0",
        "-an" if strip_audio else "-map",
    ]
    if not strip_audio:
        args.append("0:a?")
    args += [
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "__OUTPUT__",
    ]
    out = _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)
    info = probe_media(out, ffprobe="ffprobe")
    stream = require_video(info)
    if (stream.width, stream.height) != (width, height):
        raise err(
            ErrorCode.RENDER_FAILED,
            f"Kích thước đầu ra sai: {stream.width}x{stream.height}, cần {width}x{height}.",
        )
    return out


def trim_video(
    src: Path,
    dst: Path,
    *,
    in_ms: int,
    out_ms: int,
    ffmpeg: str = "ffmpeg",
    timeout: int = 1800,
    keep_audio: bool = False,
) -> Path:
    info = probe_media(src)
    duration = info.duration_ms
    if not (0 <= in_ms < out_ms <= duration + 50):
        raise err(
            ErrorCode.INVALID_INPUT,
            f"Khoảng trim không hợp lệ ({in_ms}–{out_ms} ms, clip {duration} ms).",
        )
    length = (out_ms - in_ms) / 1000
    args = [
        "-i",
        str(src),
        "-ss",
        f"{in_ms / 1000:.3f}",
        "-t",
        f"{length:.3f}",
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]
    if not keep_audio:
        args += ["-an"]
    args.append("__OUTPUT__")
    return _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)


def concat_videos(
    clips: list[Path],
    dst: Path,
    *,
    width: int,
    height: int,
    fps: int = 30,
    ffmpeg: str = "ffmpeg",
    timeout: int = 3600,
) -> Path:
    if not clips:
        raise err(ErrorCode.INVALID_INPUT, "Không có clip nào để ghép.")
    width, height = _even(width), _even(height)
    inputs: list[str] = []
    for clip in clips:
        if not Path(clip).is_file():
            raise err(ErrorCode.FILE_MISSING, f"Thiếu clip: {Path(clip).name}")
        inputs += ["-i", str(clip)]
    pads = []
    for i in range(len(clips)):
        pads.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p[v{i}]"
        )
    joined = "".join(f"[v{i}]" for i in range(len(clips)))
    filter_complex = ";".join(pads) + f";{joined}concat=n={len(clips)}:v=1:a=0[outv]"
    args = [
        *inputs,
        "-filter_complex",
        filter_complex,
        "-map",
        "[outv]",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "__OUTPUT__",
    ]
    out = _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)
    probe_media(out)
    return out


def extract_audio(
    src: Path,
    dst: Path,
    *,
    ffmpeg: str = "ffmpeg",
    sample_rate: int = 48000,
    channels: int = 2,
    timeout: int = 1800,
) -> Path:
    args = [
        "-i",
        str(src),
        "-map",
        "0:a:0",
        "-vn",
        "-ac",
        str(channels),
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        "__OUTPUT__",
    ]
    return _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)


def image_to_video(
    src: Path,
    dst: Path,
    *,
    width: int,
    height: int,
    duration_ms: int,
    fps: int = 30,
    seed: int = 0,
    ffmpeg: str = "ffmpeg",
    timeout: int = 1800,
) -> Path:
    """Create a simple Ken Burns-style MP4 from a still image (no AI model)."""
    width, height = _even(width), _even(height)
    duration_s = max(1.0, duration_ms / 1000.0)
    total = max(1, int(round(duration_s * fps)))
    # Deterministic gentle zoom direction from seed.
    rng = random.Random(seed)
    zoom_in = rng.choice([True, False])
    start = 1.0
    end = 1.08 if zoom_in else 0.94
    # Alternate pan direction slightly for variety.
    pan_x = rng.choice(["(iw-ow)/2", "(iw-ow)/2-(iw-ow)/8*on/{n}".format(n=total),
                        "(iw-ow)/2+(iw-ow)/8*on/{n}".format(n=total)])
    pan_y = "(ih-oh)/2"
    zexpr = f"{start}+({end-start})*on/{max(1,total-1)}"
    vf = (
        f"scale={width*2}:{height*2}:force_original_aspect_ratio=increase,"
        f"zoompan=z='{zexpr}':x='{pan_x}':y='{pan_y}':d={total}:s={width}x{height}:fps={fps},"
        f"format=yuv420p"
    )
    args = [
        "-loop", "1",
        "-framerate", str(fps),
        "-i", str(src),
        "-vf", vf,
        "-t", f"{duration_s:.3f}",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-an",
        "-movflags", "+faststart",
        "__OUTPUT__",
    ]
    out = _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)
    probe_media(out)
    return out


def create_silence_wav(
    dst: Path, *, duration_ms: int, sample_rate: int = 48000, channels: int = 2
) -> Path:
    seconds = max(0.05, duration_ms / 1000)
    import wave

    dst.parent.mkdir(parents=True, exist_ok=True)
    frames = int(seconds * sample_rate)
    with wave.open(str(dst), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00\x00" * frames * channels)
    return dst


def mux_narration(
    video: Path,
    narration: Path,
    dst: Path,
    *,
    video_duration_ms: int | None = None,
    volume: float = 1.0,
    ffmpeg: str = "ffmpeg",
    timeout: int = 1800,
) -> Path:
    """Attach narration, padding silence instead of cutting words."""
    duration = video_duration_ms or probe_media(video).duration_ms
    seconds = duration / 1000
    args = [
        "-i",
        str(video),
        "-i",
        str(narration),
        "-filter_complex",
        f"[1:a]aresample=48000,volume={volume:.2f},apad[aout]",
        "-map",
        "0:v:0",
        "-map",
        "[aout]",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-t",
        f"{seconds:.3f}",
        "-movflags",
        "+faststart",
        "__OUTPUT__",
    ]
    out = _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)
    probe_media(out)
    return out


def concat_audio(
    files: list[Path],
    dst: Path,
    *,
    sample_rate: int = 48000,
    channels: int = 2,
    ffmpeg: str = "ffmpeg",
    timeout: int = 1800,
) -> Path:
    if not files:
        raise err(ErrorCode.INVALID_INPUT, "Không có audio để ghép.")
    inputs: list[str] = []
    for f in files:
        inputs += ["-i", str(f)]
    pre = "".join(
        f"[{i}:a]aresample={sample_rate},aformat=channel_layouts={'stereo' if channels == 2 else 'mono'}[a{i}];"
        for i in range(len(files))
    )
    joined = "".join(f"[a{i}]" for i in range(len(files)))
    graph = pre + f"{joined}concat=n={len(files)}:v=0:a=1[aout]"
    args = [
        *inputs,
        "-filter_complex",
        graph,
        "-map",
        "[aout]",
        "-c:a",
        "pcm_s16le",
        "__OUTPUT__",
    ]
    return _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)


def pad_audio(
    src: Path,
    dst: Path,
    *,
    duration_ms: int,
    sample_rate: int = 48000,
    channels: int = 2,
    ffmpeg: str = "ffmpeg",
    timeout: int = 600,
) -> Path:
    """Pad a narration segment with silence to exactly the scene duration."""
    seconds = max(0.05, duration_ms / 1000)
    args = [
        "-i",
        str(src),
        "-af",
        "apad",
        "-t",
        f"{seconds:.3f}",
        "-ar",
        str(sample_rate),
        "-ac",
        str(channels),
        "-c:a",
        "pcm_s16le",
        "__OUTPUT__",
    ]
    return _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)


def mix_music(
    video: Path,
    music: Path,
    dst: Path,
    *,
    music_volume: float = 0.15,
    keep_original_audio: bool = True,
    ffmpeg: str = "ffmpeg",
    timeout: int = 1800,
) -> Path:
    """Mix an approved music track under existing audio, bounded by video length."""
    if not (0.0 <= music_volume <= 1.0):
        raise err(ErrorCode.INVALID_INPUT, "Âm lượng nhạc phải trong khoảng 0–1.")
    duration = probe_media(video).duration_ms / 1000
    has_source_audio = probe_media(video).audio is not None
    keep_original_audio = keep_original_audio and has_source_audio
    args = [
        "-i",
        str(video),
        "-stream_loop",
        "-1",
        "-i",
        str(music),
    ]
    if keep_original_audio:
        filter_complex = (
            f"[1:a]volume={music_volume:.2f}[music];"
            f"[0:a][music]amix=inputs=2:duration=first:dropout_transition=0,"
            f"alimiter=limit=0.95[aout]"
        )
        audio_map = "[aout]"
    else:
        filter_complex = f"[1:a]volume={music_volume:.2f},alimiter=limit=0.95[aout]"
        audio_map = "[aout]"
    args += [
        "-filter_complex",
        filter_complex,
        "-map",
        "0:v:0",
        "-map",
        audio_map,
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-t",
        f"{duration:.3f}",
        "-movflags",
        "+faststart",
        "__OUTPUT__",
    ]
    out = _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)
    probe_media(out)
    return out


def snapshot_frame(
    src: Path,
    dst: Path,
    *,
    at_ms: int = 0,
    width: int | None = None,
    ffmpeg: str = "ffmpeg",
    timeout: int = 120,
) -> Path:
    args = ["-ss", f"{max(0, at_ms) / 1000:.3f}", "-i", str(src), "-frames:v", "1"]
    if width:
        args += ["-vf", f"scale={_even(width)}:-2"]
    args += ["__OUTPUT__"]
    return _render(dst, args, ffmpeg=ffmpeg, timeout=timeout)


def validate_final(path: Path, *, decode: bool = True, ffmpeg: str = "ffmpeg") -> MediaInfo:
    info = probe_media(path)
    require_video(info)
    if info.duration_ms <= 0:
        raise err(ErrorCode.MEDIA_INVALID, "Video đầu ra có thời lượng không hợp lệ.")
    if decode:
        try:
            verify_decodable(path, ffmpeg=ffmpeg)
        except StudioError:
            raise
    return info
