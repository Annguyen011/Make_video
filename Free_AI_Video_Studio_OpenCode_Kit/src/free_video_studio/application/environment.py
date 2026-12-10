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


def _normalize_engine_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    for suffix in ("/system_stats", "/prompt", "/queue", "/object_info", "/history"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
            break
    return url


def _is_loopback(url: str) -> bool:
    try:
        from urllib.parse import urlparse

        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    return host in {"127.0.0.1", "localhost", "::1"}


def classify_engine_error(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "Hết thời gian chờ phản hồi (timeout). ComfyUI có thể đang khởi động hoặc bị treo."
    if isinstance(exc, httpx.ConnectError):
        msg = str(exc)
        low = msg.lower()
        if "refused" in low:
            return "Không kết nối được: cổng đang đóng hoặc ComfyUI chưa chạy (connection refused)."
        if "name or service not known" in low or "nodename nor servname" in low or "temporary failure" in low:
            return "Không kết nối được: không phân giải được địa chỉ host (DNS)."
        return f"Không kết nối được: {exc.__class__.__name__}. Kiểm tra URL/cổng và ComfyUI có đang chạy không."
    if isinstance(exc, httpx.InvalidURL):
        return "URL engine không hợp lệ."
    if isinstance(exc, httpx.HTTPError):
        return f"Lỗi HTTP khi kết nối engine: {exc.__class__.__name__}."
    return f"Lỗi không xác định khi kiểm tra engine: {exc.__class__.__name__}."


def check_engine(url: str, timeout: float = 4.0) -> EngineStatus:
    url = _normalize_engine_url(url)
    if not url:
        return EngineStatus(url=url, reachable=False, detail="URL ComfyUI trống.")
    try:
        from urllib.parse import urlparse

        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return EngineStatus(url=url, reachable=False, detail="URL không hợp lệ (cần http/https + host).")
    except Exception:
        return EngineStatus(url=url, reachable=False, detail="URL không hợp lệ.")

    # For loopback we trust local no-proxy behavior; httpx already respects env,
    # but we make the intent explicit and avoid accidental proxying.
    proxies = None
    if _is_loopback(url):
        proxies = {}
    try:
        with httpx.Client(timeout=timeout, proxy=None, trust_env=not _is_loopback(url)) as client:
            resp = client.get(f"{url}/system_stats")
    except httpx.HTTPError as exc:
        return EngineStatus(url=url, reachable=False, detail=classify_engine_error(exc))
    except Exception as exc:
        return EngineStatus(url=url, reachable=False, detail=classify_engine_error(exc))

    if resp.status_code != 200:
        return EngineStatus(url=url, reachable=False, detail=f"ComfyUI phản hồi HTTP {resp.status_code} (chưa sẵn sàng).")

    content_type = (resp.headers.get("content-type") or "").lower()
    try:
        stats = resp.json()
    except Exception:
        preview = (resp.text or "")[:120].replace("\n", " ")
        return EngineStatus(
            url=url,
            reachable=False,
            detail=f"Endpoint /system_stats không trả JSON hợp lệ. Content-Type={content_type or 'unknown'}. Body={preview!r}",
        )

    if not isinstance(stats, dict):
        return EngineStatus(
            url=url,
            reachable=False,
            detail="Endpoint /system_stats trả JSON nhưng không phải object; đây có thể không phải ComfyUI.",
        )

    # Minimal structural check: ComfyUI system_stats usually contains system/devices.
    has_expected = any(k in stats for k in ("system", "devices"))
    if not has_expected:
        keys = ", ".join(list(stats.keys())[:6])
        return EngineStatus(
            url=url,
            reachable=False,
            detail=f"Đã kết nối nhưng phản hồi không giống ComfyUI /system_stats (keys: {keys or 'none'}).",
            system_stats=stats,
        )

    return EngineStatus(url=url, reachable=True, system_stats=stats, detail="Kết nối ComfyUI hợp lệ.")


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
            "Không phát hiện GPU. Local video AI có thể rất chậm hoặc không chạy; "
            "có thể kết nối ComfyUI trên máy khác do bạn quản lý hoặc dùng Google Flow thủ công."
        )
    else:
        vendor = (hardware.gpu_vendor or "unknown").lower()
        torch = hardware.torch or {}
        if vendor == "nvidia":
            pass
        elif vendor == "amd":
            warnings.append(
                f"Phát hiện GPU AMD ({hardware.gpu_name}). Hỗ trợ local AI phụ thuộc ComfyUI + PyTorch ROCm phù hợp; cần kiểm tra thực tế."
            )
        elif vendor == "intel":
            warnings.append(
                f"Phát hiện GPU Intel ({hardware.gpu_name}). Local AI video nặng thường không thực dụng; nên dùng ComfyUI máy khác hoặc Flow thủ công."
            )
        else:
            warnings.append(
                f"Phát hiện GPU ({hardware.gpu_name}) nhưng chưa xác định vendor/khả năng tăng tốc. Cần kiểm tra thực tế."
            )
        if not torch.get("available"):
            warnings.append(
                "Chưa phát hiện PyTorch trong Python runtime được probe. ComfyUI có thể dùng Python/env riêng; hãy kiểm tra env ComfyUI trước khi kết luận."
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
