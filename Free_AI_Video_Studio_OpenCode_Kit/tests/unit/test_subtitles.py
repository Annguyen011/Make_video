from __future__ import annotations

import pytest

from free_video_studio.domain.errors import StudioError
from free_video_studio.infrastructure.media.subtitles import (
    SubtitleSegment,
    chunk_text,
    clamp_segments,
    distribute_segments,
    offset_segments,
    parse_srt,
    render_srt,
    validate_segments,
)


def test_chunk_text_never_drops_words() -> None:
    text = "Xin chào Việt Nam. Hôm nay trời rất đẹp! Bạn khỏe không?"
    chunks = chunk_text(text, max_chars=20)
    joined = " ".join(chunks)
    for word in ["Xin", "chào", "Việt", "Nam", "đẹp", "khỏe", "không"]:
        assert word in joined


def test_distribute_segments_sum_to_duration() -> None:
    segments = distribute_segments(["Một", "Hai hai", "Ba ba ba"], duration_ms=1000)
    assert segments[0].start_ms == 0
    assert segments[-1].end_ms == 1000
    for a, b in zip(segments, segments[1:]):
        assert a.end_ms == b.start_ms


def test_srt_roundtrip_unicode() -> None:
    segments = [
        SubtitleSegment(0, 500, "Xin chào"),
        SubtitleSegment(500, 1200, "Tiếng Việt có dấu"),
    ]
    text = render_srt(segments, final_duration_ms=1200)
    parsed = parse_srt(text)
    assert [s.text for s in parsed] == ["Xin chào", "Tiếng Việt có dấu"]
    assert [s.start_ms for s in parsed] == [0, 500]


def test_overlap_rejected() -> None:
    with pytest.raises(StudioError):
        validate_segments(
            [SubtitleSegment(0, 600, "a"), SubtitleSegment(500, 900, "b")]
        )


def test_zero_length_rejected() -> None:
    with pytest.raises(StudioError):
        validate_segments([SubtitleSegment(100, 100, "a")])


def test_last_end_exceeds_duration_rejected() -> None:
    with pytest.raises(StudioError):
        render_srt([SubtitleSegment(0, 900, "a")], final_duration_ms=800)


def test_offset_and_clamp() -> None:
    segments = [SubtitleSegment(0, 400, "a"), SubtitleSegment(400, 800, "b")]
    shifted = offset_segments(segments, 1000)
    assert shifted[0].start_ms == 1000
    clamped = clamp_segments(shifted, max_end_ms=1500)
    assert clamped[-1].end_ms == 1500
    assert len(clamped) == 2
