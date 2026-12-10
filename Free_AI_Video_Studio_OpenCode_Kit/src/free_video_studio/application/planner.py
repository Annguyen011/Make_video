"""Scene planning: deterministic split by default, optional local LLM.

One prompt is never silently expanded into ten unrelated scenes: the planner
only structures what the user wrote, and the user previews/edits the result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..domain.errors import ErrorCode, StudioError
from ..domain.models import VisualMode
from ..domain.scene import SceneInput
from ..infrastructure.providers.local_llm import LocalLlmPlanner

_SENTENCE = re.compile(r"(?<=[.!?;…])\s+|\n+")


def split_script(text: str, *, max_scenes: int = 30) -> list[str]:
    """Deterministic split by paragraphs, then sentences; never invents text."""
    text = text.strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    for paragraph in paragraphs:
        if len(chunks) >= max_scenes:
            break
        parts = [p.strip() for p in _SENTENCE.split(paragraph) if p.strip()]
        if len(parts) <= 1:
            chunks.append(paragraph)
            continue
        for part in parts:
            if len(chunks) >= max_scenes:
                break
            chunks.append(part)
    return chunks[:max_scenes]


@dataclass
class PlannerService:
    local: LocalLlmPlanner | None = None
    max_scenes: int = 30

    def plan(
        self,
        prompt_or_script: str,
        *,
        scene_count: int | None = None,
        use_llm: bool = False,
    ) -> list[SceneInput]:
        if use_llm and self.local is not None:
            data = self.local.plan(prompt_or_script, scene_count=scene_count)
            scenes = [
                SceneInput(
                    ordinal=i,
                    mode=VisualMode.T2V,
                    prompt=item["prompt"],
                    motion_prompt=item.get("motion_prompt") or None,
                )
                for i, item in enumerate(data["scenes"][: self.max_scenes])
            ]
            if not scenes:
                raise StudioError(ErrorCode.GENERATION_FAILED, "Planner không tạo được cảnh nào.")
            return scenes
        chunks = split_script(prompt_or_script, max_scenes=self.max_scenes)
        if scene_count:
            chunks = _rebalance(chunks, scene_count)
        return [SceneInput(ordinal=i, mode=VisualMode.T2V, prompt=c) for i, c in enumerate(chunks)]


def _rebalance(chunks: list[str], wanted: int) -> list[str]:
    if not chunks or wanted <= 0:
        return chunks
    if wanted >= len(chunks):
        return chunks
    # Merge consecutive chunks evenly, preserving the original text order.
    merged: list[str] = []
    size = len(chunks) / wanted
    for i in range(wanted):
        start = int(round(i * size))
        end = int(round((i + 1) * size))
        segment = " ".join(chunks[start:end]).strip()
        if segment:
            merged.append(segment)
    return merged
