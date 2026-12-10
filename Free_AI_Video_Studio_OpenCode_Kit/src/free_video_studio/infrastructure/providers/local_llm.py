"""Optional local LLM adapter (scene planner / translation only).

Strict typed JSON over a one-shot subprocess. No network, no shell, no research
about the topic: the planner only structures the user's own prompt/script.
"""

from __future__ import annotations

import json
import shlex
import subprocess
from dataclasses import dataclass

from ...domain.errors import ErrorCode, err


@dataclass
class LocalLlmPlanner:
    command: str
    timeout: float = 300.0
    provider_id: str = "local.llm"

    def plan(self, prompt: str, *, scene_count: int | None = None) -> dict:
        request = {
            "operation": "plan_scenes",
            "prompt": prompt,
            "scene_count": scene_count,
            "output_schema": {
                "scenes": [{"prompt": "string", "motion_prompt": "string|null"}]
            },
            "rules": [
                "Chỉ chia nhỏ nội dung người dùng đã cung cấp, không nghiên cứu chủ đề mới.",
                "Trả JSON đúng schema, không markdown, không giải thích.",
                "Giữ nguyên ngôn ngữ gốc của prompt.",
            ],
        }
        try:
            proc = subprocess.run(
                shlex.split(self.command),
                input=json.dumps(request, ensure_ascii=False) + "\n",
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise err(
                ErrorCode.PROVIDER_UNREACHABLE,
                "Không chạy được local LLM planner.",
                "Kiểm tra lệnh trong Cài đặt.",
            ) from exc
        output = (proc.stdout or "").strip()
        if not output:
            raise err(ErrorCode.GENERATION_FAILED, "Local LLM không trả kết quả.")
        try:
            data = json.loads(output)
        except json.JSONDecodeError as exc:
            raise err(
                ErrorCode.GENERATION_FAILED,
                "Local LLM trả JSON không hợp lệ (không dùng output mù).",
            ) from exc
        scenes = data.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            raise err(ErrorCode.GENERATION_FAILED, "Local LLM thiếu danh sách scenes.")
        for item in scenes:
            if not isinstance(item, dict) or not isinstance(item.get("prompt"), str):
                raise err(ErrorCode.GENERATION_FAILED, "Scene JSON sai schema.")
        return data
