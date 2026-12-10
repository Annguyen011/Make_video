from __future__ import annotations

import pytest

from free_video_studio.application.comfy_manager import (
    build_comfy_args,
    parse_comfy_command,
)


def test_comfy_command_preserves_cpu_flag_and_uses_configured_host_port() -> None:
    extra_args = parse_comfy_command(
        "python3 main.py --listen 0.0.0.0 --port 9000 --cpu"
    )

    assert extra_args == ["--cpu"]
    assert build_comfy_args(
        host="127.0.0.1",
        port=8188,
        extra_args=extra_args,
    ) == ["main.py", "--listen", "127.0.0.1", "--port", "8188", "--cpu"]


def test_comfy_command_accepts_equals_flags_and_flags_only() -> None:
    assert parse_comfy_command("python main.py --listen=0.0.0.0 --port=9000 --cpu") == [
        "--cpu"
    ]
    assert parse_comfy_command("--cpu") == ["--cpu"]


@pytest.mark.parametrize(
    "command",
    [
        "python main.py --cpu 'unfinished",
        "python main.py --port --cpu",
        "python start_server.py --cpu",
    ],
)
def test_comfy_command_rejects_malformed_or_unsupported_commands(command: str) -> None:
    with pytest.raises(ValueError):
        parse_comfy_command(command)
