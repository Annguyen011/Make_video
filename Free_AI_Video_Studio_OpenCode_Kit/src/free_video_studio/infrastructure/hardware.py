"""Hardware and operating-system inspection.

Every value is measured or ``None`` (Unknown). Nothing is guessed and no
driver is installed or changed.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HardwareInfo:
    os_name: str
    os_version: str
    cpu_count: int | None
    ram_total_mib: int | None
    ram_available_mib: int | None
    gpu_name: str | None
    vram_total_mib: int | None
    disk_free_gib: float | None

    def to_dict(self) -> dict:
        return {
            "os_name": self.os_name,
            "os_version": self.os_version,
            "cpu_count": self.cpu_count,
            "ram_total_mib": self.ram_total_mib,
            "ram_available_mib": self.ram_available_mib,
            "gpu_name": self.gpu_name,
            "vram_total_mib": self.vram_total_mib,
            "disk_free_gib": self.disk_free_gib,
        }


def _meminfo() -> tuple[int | None, int | None]:
    total = available = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                total = int(line.split()[1]) // 1024
            elif line.startswith("MemAvailable:"):
                available = int(line.split()[1]) // 1024
    except OSError:
        pass
    return total, available


def _gpu() -> tuple[str | None, int | None]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None, None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if out.returncode == 0 and out.stdout.strip():
            first = out.stdout.strip().splitlines()[0]
            name, _, mib = first.partition(",")
            return name.strip(), int(mib.strip()) if mib.strip() else None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None, None


def inspect_hardware(workspace: Path | None = None) -> HardwareInfo:
    total, available = _meminfo()
    gpu_name, vram = _gpu()
    disk_free = None
    try:
        usage = shutil.disk_usage(str(workspace) if workspace and workspace.exists() else Path.home())
        disk_free = round(usage.free / (1024**3), 1)
    except OSError:
        pass
    return HardwareInfo(
        os_name=platform.system() or "Unknown",
        os_version=platform.release() or "Unknown",
        cpu_count=os.cpu_count(),
        ram_total_mib=total,
        ram_available_mib=available,
        gpu_name=gpu_name,
        vram_total_mib=vram,
        disk_free_gib=disk_free,
    )
