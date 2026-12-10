from __future__ import annotations

from pathlib import Path

from free_video_studio.infrastructure.hardware import inspect_hardware


def test_hardware_reports_measured_values(tmp_path: Path) -> None:
    info = inspect_hardware(tmp_path)
    assert info.os_name
    assert info.cpu_count is None or info.cpu_count >= 1
    assert info.ram_total_mib is None or info.ram_total_mib > 0
    # GPU is None on machines without a detectable NVIDIA GPU: Unknown is honest.
    assert info.gpu_name is None or isinstance(info.gpu_name, str)
    assert info.disk_free_gib is None or info.disk_free_gib >= 0
