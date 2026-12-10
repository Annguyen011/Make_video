"""SRT subtitle generation and validation.

Segments must be monotonic and non-overlapping, ``start < end``, and the last
end must not exceed the final video duration. Unicode is preserved.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ...domain.errors import ErrorCode, StudioError


@dataclass(frozen=True)
class SubtitleSegment:
    start_ms: int
    end_ms: int
    text: str

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


def format_timestamp(ms: int) -> str:
    if ms < 0:
        raise ValueError("timestamp âm")
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def parse_timestamp(value: str) -> int:
    match = re.match(r"(\d+):(\d{2}):(\d{2})[,.](\d{3})", value.strip())
    if not match:
        raise StudioError(ErrorCode.SUBTITLE_ALIGNMENT_FAILED, f"Timestamp SRT không hợp lệ: {value}")
    h, m, s, ms = (int(g) for g in match.groups())
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def validate_segments(
    segments: list[SubtitleSegment], *, final_duration_ms: int | None = None
) -> None:
    previous_end = -1
    for seg in segments:
        if seg.start_ms < 0 or seg.end_ms <= seg.start_ms:
            raise StudioError(
                ErrorCode.SUBTITLE_ALIGNMENT_FAILED,
                f"Đoạn phụ đề không hợp lệ: {seg.start_ms}–{seg.end_ms} ms.",
            )
        if seg.start_ms < previous_end:
            raise StudioError(
                ErrorCode.SUBTITLE_ALIGNMENT_FAILED,
                "Phụ đề chồng lấn hoặc không theo thứ tự.",
            )
        if final_duration_ms is not None and seg.end_ms > final_duration_ms:
            raise StudioError(
                ErrorCode.SUBTITLE_ALIGNMENT_FAILED,
                f"Phụ đề vượt quá thời lượng video ({seg.end_ms} > {final_duration_ms} ms).",
            )
        previous_end = seg.end_ms


def render_srt(segments: list[SubtitleSegment], *, final_duration_ms: int | None = None) -> str:
    validate_segments(segments, final_duration_ms=final_duration_ms)
    blocks = []
    for idx, seg in enumerate(segments, start=1):
        blocks.append(
            f"{idx}\n{format_timestamp(seg.start_ms)} --> {format_timestamp(seg.end_ms)}\n{seg.text.strip()}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def parse_srt(text: str) -> list[SubtitleSegment]:
    segments: list[SubtitleSegment] = []
    blocks = re.split(r"\n\s*\n", text.strip())
    for block in blocks:
        lines = [line for line in block.splitlines() if line.strip() != ""]
        if len(lines) < 2:
            continue
        time_line = lines[1] if "-->" in lines[1] else lines[0]
        if "-->" not in time_line:
            continue
        start_raw, end_raw = [p.strip() for p in time_line.split("-->", 1)]
        text_lines = lines[2:] if time_line == lines[1] else lines[1:]
        segments.append(
            SubtitleSegment(
                start_ms=parse_timestamp(start_raw),
                end_ms=parse_timestamp(end_raw.split()[0]),
                text="\n".join(text_lines).strip(),
            )
        )
    return segments


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?;:…])\s+|\n+")


def chunk_text(text: str, *, max_chars: int = 72) -> list[str]:
    """Sentence-aware chunks, never dropping words."""
    text = " ".join(text.split())
    if not text:
        return []
    parts = [p.strip() for p in _SENTENCE_SPLIT.split(text) if p and p.strip()]
    chunks: list[str] = []
    for part in parts:
        if len(part) <= max_chars:
            chunks.append(part)
            continue
        words = part.split(" ")
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > max_chars:
                chunks.append(current)
                current = word
            else:
                current = candidate
        if current:
            chunks.append(current)
    return chunks


def distribute_segments(
    chunks: list[str], *, duration_ms: int, start_ms: int = 0
) -> list[SubtitleSegment]:
    """Distribute chunks proportionally to characters within a duration."""
    if not chunks or duration_ms <= 0:
        return []
    total_chars = sum(len(c) for c in chunks) or 1
    segments: list[SubtitleSegment] = []
    cursor = start_ms
    remaining_ms = duration_ms
    remaining_chars = total_chars
    for idx, chunk in enumerate(chunks):
        if idx == len(chunks) - 1:
            length = remaining_ms
        else:
            length = max(250, int(remaining_ms * len(chunk) / max(1, remaining_chars)))
            length = min(length, remaining_ms - 250 * (len(chunks) - idx - 1))
        length = max(1, length)
        segments.append(
            SubtitleSegment(start_ms=cursor, end_ms=cursor + length, text=chunk)
        )
        cursor += length
        remaining_ms -= length
        remaining_chars -= len(chunk)
    return segments


def offset_segments(
    segments: list[SubtitleSegment], offset_ms: int
) -> list[SubtitleSegment]:
    return [
        SubtitleSegment(s.start_ms + offset_ms, s.end_ms + offset_ms, s.text)
        for s in segments
    ]


def clamp_segments(
    segments: list[SubtitleSegment], *, max_end_ms: int
) -> list[SubtitleSegment]:
    out = []
    for seg in segments:
        if seg.start_ms >= max_end_ms:
            continue
        out.append(
            SubtitleSegment(seg.start_ms, min(seg.end_ms, max_end_ms), seg.text)
        )
    return out
