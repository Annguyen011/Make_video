from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from tests.fixtures.media import has_ffmpeg, make_clip, make_tone

pytestmark = pytest.mark.skipif(not has_ffmpeg(), reason="ffmpeg/ffprobe không có")

from free_video_studio.infrastructure.media.ffmpeg import (  # noqa: E402
    concat_videos,
    create_silence_wav,
    mux_narration,
    normalize_video,
    snapshot_frame,
    trim_video,
    validate_final,
)
from free_video_studio.infrastructure.media.probe import probe_media  # noqa: E402


def _center_rgb(path: Path) -> tuple[int, int, int]:
    img = Image.open(path).convert("RGB")
    return img.getpixel((img.width // 2, img.height // 2))


def _dominant(path: Path) -> str:
    r, g, b = _center_rgb(path)
    if r >= g and r >= b:
        return "red"
    if g >= r and g >= b:
        return "green"
    return "blue"


def test_normalize_to_9_16(tmp_path: Path) -> None:
    src = make_clip(tmp_path / "src.mp4", width=320, height=240, duration=1)
    out = normalize_video(src, tmp_path / "out.mp4", width=360, height=640, fps=30)
    info = validate_final(out)
    assert (info.width, info.height) == (360, 640)
    assert info.video is not None
    assert abs(info.duration_ms - 1000) < 150
    assert info.audio_streams == ()


def test_trim_bounds(tmp_path: Path) -> None:
    src = make_clip(tmp_path / "src.mp4", duration=1)
    out = trim_video(src, tmp_path / "trim.mp4", in_ms=200, out_ms=800)
    info = probe_media(out)
    assert abs(info.duration_ms - 600) < 120


def test_concat_reorder_and_duration(tmp_path: Path) -> None:
    red = make_clip(tmp_path / "red.mp4", color="red", duration=1)
    green = make_clip(tmp_path / "green.mp4", color="green", duration=1)
    blue = make_clip(tmp_path / "blue.mp4", color="blue", duration=1)
    out = concat_videos(
        [blue, red, green], tmp_path / "joined.mp4", width=180, height=320, fps=30
    )
    info = validate_final(out)
    assert abs(info.duration_ms - 3000) < 250
    for t_ms, expected in ((500, "blue"), (1500, "red"), (2500, "green")):
        frame = snapshot_frame(out, tmp_path / f"f{t_ms}.png", at_ms=t_ms)
        assert _dominant(frame) == expected, (t_ms, _center_rgb(frame))


def test_mux_narration_pads_without_cutting_words(tmp_path: Path) -> None:
    video = make_clip(tmp_path / "v.mp4", duration=2)
    tone = make_tone(tmp_path / "voice.wav", duration=1)
    out = mux_narration(video, tone, tmp_path / "narrated.mp4")
    info = probe_media(out)
    assert info.audio is not None
    assert abs(info.duration_ms - 2000) < 200


def test_silence_wav(tmp_path: Path) -> None:
    from free_video_studio.infrastructure.media.probe import probe_media as probe

    wav = create_silence_wav(tmp_path / "silence.wav", duration_ms=1500)
    info = probe(wav)
    assert abs(info.duration_ms - 1500) < 60
    assert info.audio is not None


def test_invalid_trim_rejected(tmp_path: Path) -> None:
    from free_video_studio.domain.errors import StudioError
    from free_video_studio.infrastructure.media.ffmpeg import trim_video as trim

    src = make_clip(tmp_path / "s.mp4", duration=1)
    with pytest.raises(StudioError):
        trim(src, tmp_path / "x.mp4", in_ms=800, out_ms=200)


def test_normalize_strips_source_audio_by_default(tmp_path: Path) -> None:
    import subprocess

    video = make_clip(tmp_path / "v.mp4", duration=1)
    tone = make_tone(tmp_path / "a.wav", duration=1)
    with_audio = tmp_path / "av.mp4"
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostdin", "-y",
            "-i", str(video), "-i", str(tone),
            "-map", "0:v:0", "-map", "1:a:0", "-shortest",
            "-c:v", "copy", "-c:a", "aac", str(with_audio),
        ],
        check=True,
        capture_output=True,
    )
    assert probe_media(with_audio).audio_streams
    out = normalize_video(with_audio, tmp_path / "out.mp4", width=180, height=320)
    assert probe_media(out).audio_streams == ()
