from __future__ import annotations

import sys
from pathlib import Path

import pytest

from free_video_studio.application.planner import PlannerService, split_script
from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.infrastructure.providers.local_llm import LocalLlmPlanner

SCRIPT = """Cảnh đầu tiên: buổi sáng ở làng quê.
Tiếng gà gáy vang xa.

Chiều về, trẻ em chạy trên con đường đất. Nắng vàng rực rỡ."""


def test_split_script_is_deterministic_and_lossless() -> None:
    chunks = split_script(SCRIPT)
    assert chunks
    assert chunks == split_script(SCRIPT)
    joined = " ".join(chunks)
    for word in ["làng quê", "gà gáy", "trẻ em", "Nắng vàng"]:
        assert word in joined


def test_split_respects_max() -> None:
    text = "\n\n".join(f"Đoạn {i}." for i in range(50))
    assert len(split_script(text, max_scenes=5)) == 5


def test_planner_default_t2v() -> None:
    scenes = PlannerService().plan(SCRIPT)
    assert all(s.mode.value == "t2v" for s in scenes)
    assert [s.ordinal for s in scenes] == list(range(len(scenes)))


def test_planner_rebalances():
    scenes = PlannerService().plan("Một. Hai. Ba. Bốn.", scene_count=2)
    assert len(scenes) == 2


def _fake_llm(tmp_path: Path, output: str) -> LocalLlmPlanner:
    script = tmp_path / "fake_llm.py"
    script.write_text(
        "import sys\nsys.stdin.readline()\nprint(" + repr(output) + ")\n", encoding="utf-8"
    )
    return LocalLlmPlanner(command=f"{sys.executable} {script}")


def test_local_llm_valid_json(tmp_path: Path) -> None:
    llm = _fake_llm(
        tmp_path,
        '{"scenes": [{"prompt": "Cảnh A", "motion_prompt": "pan"}, {"prompt": "Cảnh B"}]}',
    )
    scenes = PlannerService(local=llm).plan("gốc", use_llm=True)
    assert [s.prompt for s in scenes] == ["Cảnh A", "Cảnh B"]
    assert scenes[0].motion_prompt == "pan"


def test_local_llm_invalid_json_rejected(tmp_path: Path) -> None:
    llm = _fake_llm(tmp_path, "```json\n{\"scenes\": []}\n```")
    with pytest.raises(StudioError) as exc:
        PlannerService(local=llm).plan("gốc", use_llm=True)
    assert exc.value.code == ErrorCode.GENERATION_FAILED


def test_local_llm_wrong_schema_rejected(tmp_path: Path) -> None:
    llm = _fake_llm(tmp_path, '{"scenes": [{"prompt": 123}]}')
    with pytest.raises(StudioError):
        PlannerService(local=llm).plan("gốc", use_llm=True)
