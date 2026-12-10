"""First-run and on-demand environment checks.

Reports what is available without installing anything. Missing tools are
actionable warnings, not crashes.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from ..config import AppConfig
from ..infrastructure.hardware import HardwareInfo, inspect_hardware


@dataclass
class ToolStatus:
    name: str
    found: bool
    path: str | None = None
    version: str | None = None
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "found": self.found,
            "path": self.path,
            "version": self.version,
            "detail": self.detail,
        }


@dataclass
class EngineStatus:
    url: str
    reachable: bool
    detail: str = ""
    system_stats: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "reachable": self.reachable,
            "detail": self.detail,
            "system_stats": self.system_stats,
        }


@dataclass
class EnvironmentReport:
    ffmpeg: ToolStatus
    ffprobe: ToolStatus
    engine: EngineStatus
    hardware: HardwareInfo
    workspace: Path
    disk_ok: bool
    warnings: list[str] = field(default_factory=list)

    @property
    def can_compose(self) -> bool:
        return self.ffmpeg.found and self.ffprobe.found

    @property
    def can_generate_ai(self) -> bool:
        return self.engine.reachable

    def to_dict(self) -> dict:
        return {
            "ffmpeg": self.ffmpeg.to_dict(),
            "ffprobe": self.ffprobe.to_dict(),
            "engine": self.engine.to_dict(),
            "hardware": self.hardware.to_dict(),
            "workspace": str(self.workspace),
            "disk_ok": self.disk_ok,
            "warnings": list(self.warnings),
            "can_compose": self.can_compose,
            "can_generate_ai": self.can_generate_ai,
        }


def _tool(name: str, path_setting: str, args: list[str]) -> ToolStatus:
    exe = shutil.which(path_setting)
    if not exe:
        return ToolStatus(
            name=name,
            found=False,
            detail=f"Không tìm thấy '{path_setting}'. Cài FFmpeg và trỏ đường dẫn trong Cài đặt.",
        )
    try:
        out = subprocess.run(
            [exe, *args], capture_output=True, text=True, timeout=15, check=False
        )
        first = (out.stdout or out.stderr).splitlines()[0] if (out.stdout or out.stderr) else ""
        return ToolStatus(name=name, found=True, path=exe, version=first.strip() or None)
    except (OSError, subprocess.SubprocessError) as exc:
        return ToolStatus(name=name, found=True, path=exe, detail=str(exc))


def check_engine(url: str, timeout: float = 4.0) -> EngineStatus:
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{url.rstrip('/')}/system_stats")
        if resp.status_code == 200:
            try:
                stats = resp.json()
            except ValueError:
                stats = {}
            return EngineStatus(url=url, reachable=True, system_stats=stats)
        return EngineStatus(url=url, reachable=False, detail=f"HTTP {resp.status_code}")
    except httpx.HTTPError as exc:
        return EngineStatus(
            url=url,
            reachable=False,
            detail=f"Không kết nối được: {exc.__class__.__name__}",
        )


def check_environment(config: AppConfig) -> EnvironmentReport:
    ffmpeg = _tool("FFmpeg", config.ffmpeg_path, ["-version"])
    ffprobe = _tool("ffprobe", config.ffprobe_path, ["-version"])
    engine = check_engine(config.comfyui_url)
    hardware = inspect_hardware(config.workspace_dir)
    disk_ok = (hardware.disk_free_gib or 0) >= config.min_free_disk_gib
    warnings: list[str] = []
    if not ffmpeg.found or not ffprobe.found:
        warnings.append("Thiếu FFmpeg/ffprobe: chỉ có thể quản lý thư viện, chưa ghép/xuất video.")
    if not disk_ok:
        warnings.append(
            f"Dung lượng trống dưới {config.min_free_disk_gib} GiB: hãy giải phóng ổ đĩa trước khi render."
        )
    if not engine.reachable:
        warnings.append(
            "Chưa kết nối ComfyUI: tạo video AI bị tắt. Bạn vẫn có thể import và ghép clip có sẵn."
        )
    if hardware.gpu_name is None:
        warnings.append(
            "Không phát hiện GPU NVIDIA qua nvidia-smi. Local video AI có thể rất chậm hoặc không chạy; "
            "có thể kết nối ComfyUI trên máy khác do bạn quản lý hoặc dùng Google Flow thủ công."
        )
    config.workspace_dir.mkdir(parents=True, exist_ok=True)
    return EnvironmentReport(
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        engine=engine,
        hardware=hardware,
        workspace=config.workspace_dir,
        disk_ok=disk_ok,
        warnings=warnings,
    )
