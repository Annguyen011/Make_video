"""Hardware and operating-system inspection.

Every value is measured or ``None`` (Unknown). Nothing is guessed and no
driver is installed or changed.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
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
    gpu_vendor: str | None = None  # nvidia|amd|intel|unknown|None
    gpus: list[dict] = field(default_factory=list)
    torch: dict = field(default_factory=dict)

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
            "gpu_vendor": self.gpu_vendor,
            "gpus": list(self.gpus),
            "torch": dict(self.torch),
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


def _run(cmd: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _nvidia_gpus() -> list[dict]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    out = _run([exe, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"])
    if out is None or out.returncode != 0:
        return []
    gpus: list[dict] = []
    for line in (out.stdout or "").strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if not parts or not parts[0]:
            continue
        vram = None
        if len(parts) > 1:
            try:
                vram = int(float(parts[1]))
            except ValueError:
                vram = None
        gpus.append({"vendor": "nvidia", "name": parts[0], "vram_total_mib": vram, "driver": parts[2] if len(parts) > 2 else None, "source": "nvidia-smi"})
    return gpus


def _lspci_gpus() -> list[dict]:
    exe = shutil.which("lspci")
    if not exe:
        return []
    out = _run([exe])
    if out is None or out.returncode != 0:
        return []
    gpus: list[dict] = []
    for line in (out.stdout or "").splitlines():
        low = line.lower()
        if not ("vga compatible controller" in low or "3d controller" in low or "display controller" in low):
            continue
        name = line.split(":", 2)[-1].strip()
        vendor = "unknown"
        if "nvidia" in low:
            vendor = "nvidia"
        elif "intel" in low:
            vendor = "intel"
        elif "amd" in low or "advanced micro devices" in low or "radeon" in low:
            vendor = "amd"
        elif " ati " in f" {low} " or low.startswith("ati "):
            vendor = "amd"
        gpus.append({"vendor": vendor, "name": name, "vram_total_mib": None, "source": "lspci"})
    return gpus


def _merge_gpus(nvidia: list[dict], lspci: list[dict]) -> list[dict]:
    merged: list[dict] = list(nvidia)
    seen = {str(g.get("name", "")).lower() for g in merged}
    for g in lspci:
        name = str(g.get("name", "")).lower()
        if g.get("vendor") == "nvidia" and merged:
            continue
        if name and name in seen:
            continue
        merged.append(g)
        if name:
            seen.add(name)
    return merged


def _detect_torch(python_exe: str | None = None) -> dict:
    exe = python_exe or shutil.which("python3") or shutil.which("python")
    if not exe:
        return {"available": False, "detail": "python_not_found"}
    code = (
        "import json\n"
        "try:\n"
        " import torch\n"
        " info={'available':True,'version':getattr(torch,'__version__',None),"
        "'cuda_available':bool(torch.cuda.is_available()) if hasattr(torch,'cuda') else False,"
        "'cuda_version':getattr(getattr(torch,'version',None),'cuda',None),"
        "'hip_version':getattr(getattr(torch,'version',None),'hip',None),"
        "'mps_available':bool(getattr(getattr(torch,'backends',None),'mps',None) and torch.backends.mps.is_available())}\n"
        " print(json.dumps(info))\n"
        "except Exception as e:\n"
        " print(json.dumps({'available':False,'detail':type(e).__name__,'message':str(e)[:200]}))\n"
    )
    out = _run([exe, "-c", code], timeout=15.0)
    if out is None:
        return {"available": False, "detail": "probe_failed"}
    line = (out.stdout or "").strip().splitlines()
    if not line:
        detail = (out.stderr or out.stdout or "").strip()[:200] or "no_output"
        return {"available": False, "detail": detail}
    try:
        return json.loads(line[-1])
    except Exception:
        return {"available": False, "detail": "invalid_probe_output"}


def inspect_hardware(workspace: Path | None = None, *, torch_python: str | None = None) -> HardwareInfo:
    total, available = _meminfo()
    nvidia = _nvidia_gpus()
    lspci = _lspci_gpus()
    gpus = _merge_gpus(nvidia, lspci)
    gpu_name = gpus[0].get("name") if gpus else None
    vram = gpus[0].get("vram_total_mib") if gpus else None
    for g in gpus:
        if g.get("vram_total_mib") is not None:
            if gpu_name == g.get("name") or vram is None:
                vram = g.get("vram_total_mib")
            break
    vendor = gpus[0].get("vendor") if gpus else None
    disk_free_gib = None
    target = workspace or Path.cwd()
    try:
        target.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(target)
        disk_free_gib = round(usage.free / (1024**3), 2)
    except OSError:
        pass
    torch_info = _detect_torch(torch_python)
    return HardwareInfo(
        os_name=platform.system() or "unknown",
        os_version=platform.release() or platform.version() or "unknown",
        cpu_count=os.cpu_count(),
        ram_total_mib=total,
        ram_available_mib=available,
        gpu_name=gpu_name,
        vram_total_mib=vram,
        disk_free_gib=disk_free_gib,
        gpu_vendor=vendor,
        gpus=gpus,
        torch=torch_info,
    )
