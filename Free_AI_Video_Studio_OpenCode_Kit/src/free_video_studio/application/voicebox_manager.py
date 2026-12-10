"""Manage a local Voicebox backend as an app-owned subprocess.

Goal: user runs Make_video only; Make_video can download/install/start Voicebox.
This is best-effort and fully local. Heavy ML dependencies are installed only
after the user explicitly clicks install.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

DEFAULT_VOICEBOX_REPO = "https://github.com/jamiepine/voicebox.git"
DEFAULT_VOICEBOX_REF = "main"

# Packages that must be importable in the Voicebox venv for the backend to start.
REQUIRED_VOICEBOX_PACKAGES = ["fastapi", "uvicorn", "torch", "transformers"]

# Minimum free disk space (MB) required before starting an install.
MIN_FREE_DISK_MB = 2000

# Default Voicebox port — must match config.voicebox_url default.
DEFAULT_PORT = 17493


def _venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _port_in_use(host: str, port: int, timeout: float = 1.0) -> bool:
    """Check if a TCP port is already listening (by any process)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, port)) == 0


@dataclass
class VoiceboxInstallState:
    repo_dir: Path
    venv_dir: Path
    log_tail: list[str] = field(default_factory=list)
    install_stage: str = ""
    install_progress: int = 0

    @property
    def python_exe(self) -> Path:
        return _venv_python(self.venv_dir)

    @property
    def is_cloned(self) -> bool:
        return (self.repo_dir / "backend" / "main.py").is_file()

    @property
    def is_installed(self) -> bool:
        if not (self.python_exe.is_file() and self.is_cloned):
            return False
        # Verify required packages are importable — a venv with torch missing
        # is not a working installation.
        py = str(self.python_exe)
        code = (
            "import importlib; "
            "mods = ['fastapi', 'uvicorn', 'torch', 'transformers']; "
            "missing = [m for m in mods if importlib.util.find_spec(m) is None]; "
            "print('MISSING:' + ','.join(missing))"
        )
        try:
            proc = subprocess.run(
                [py, "-c", code],
                capture_output=True, text=True, timeout=30, check=False,
            )
            out = (proc.stdout or "").strip()
            missing = out.split("MISSING:", 1)[-1] if "MISSING:" in out else ""
            return not missing
        except Exception:
            return False

    def add_log(self, line: str) -> None:
        line = (line or "").rstrip()
        if not line:
            return
        self.log_tail.append(line)
        if len(self.log_tail) > 400:
            self.log_tail = self.log_tail[-400:]


class VoiceboxServiceState:
    """Thread-safe service lifecycle states."""

    NOT_INSTALLED = "NOT_INSTALLED"
    INSTALLING = "INSTALLING"
    REPAIRING = "REPAIRING"
    STARTING = "STARTING"
    DOWNLOADING_MODEL = "DOWNLOADING_MODEL"
    READY = "READY"
    BUSY = "BUSY"
    DEGRADED = "DEGRADED"
    STOPPED = "STOPPED"
    FAILED = "FAILED"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = self.NOT_INSTALLED
        self._detail: str = ""
        self._error: str | None = None

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def detail(self) -> str:
        with self._lock:
            return self._detail

    @property
    def error(self) -> str | None:
        with self._lock:
            return self._error

    def set(self, state: str, detail: str = "", error: str | None = None) -> None:
        with self._lock:
            self._state = state
            self._detail = detail
            self._error = error


class VoiceboxManager:
    """Manages Voicebox backend installation, startup, and shutdown.

    Thread-safe. Only one start/stop/install can run at a time.
    """

    def __init__(self, root_dir: Path, port: int = DEFAULT_PORT) -> None:
        self.root_dir = root_dir
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.repo_dir = self.root_dir / "voicebox"
        self.venv_dir = self.root_dir / "venv"
        self.data_dir = self.root_dir / "data"
        self.state_obj = VoiceboxInstallState(repo_dir=self.repo_dir, venv_dir=self.venv_dir)
        self.process: subprocess.Popen[str] | None = None
        self.port = port
        self.host = "127.0.0.1"
        self.log_path = self.root_dir / "voicebox.log"
        self._log_file = None
        self._start_lock = threading.Lock()
        self.lifecycle = VoiceboxServiceState()
        self._startup_callbacks: list = []

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def add_startup_callback(self, cb) -> None:
        self._startup_callbacks.append(cb)

    def _notify_startup(self, state: str, detail: str = "", error: str | None = None) -> None:
        self.lifecycle.set(state, detail, error)
        for cb in self._startup_callbacks:
            try:
                cb(state, detail, error)
            except Exception:
                pass

    # -- installation -----------------------------------------------------

    def ensure_cloned(self, repo_url: str = DEFAULT_VOICEBOX_REPO) -> None:
        if self.state_obj.is_cloned:
            return
        if self.repo_dir.is_symlink():
            raise RuntimeError(
                f"Thư mục Voicebox không được là symlink: {self.repo_dir}"
            )
        if self.repo_dir.exists():
            try:
                self.repo_dir.rmdir()
            except OSError as exc:
                raise RuntimeError(
                    f"Thư mục Voicebox đã tồn tại nhưng không hợp lệ: {self.repo_dir}. "
                    "Hãy đổi tên hoặc tự kiểm tra thư mục trước khi cài lại."
                ) from exc
        bundled = Path(__file__).resolve().parents[3] / "third_party" / "voicebox"
        if (bundled / "backend" / "main.py").is_file():
            if not self.repo_dir.exists():
                shutil.copytree(
                    bundled, self.repo_dir,
                    ignore=shutil.ignore_patterns('.git', '__pycache__', '.venv', 'node_modules'),
                )
            self.state_obj.add_log(f"[app] Dùng Voicebox có sẵn trong Make_video: {bundled}")
            return
        self.state_obj.add_log("[app] Không có Voicebox đi kèm; tải source upstream khi cài đặt.")
        git = shutil.which("git")
        if not git:
            raise RuntimeError("Cần git để tải Voicebox. Hãy cài git rồi thử lại.")
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self._run([git, "clone", "--depth", "1", repo_url, str(self.repo_dir)], timeout=600)

    def ensure_venv(self) -> None:
        if self.state_obj.python_exe.is_file():
            return
        py = shutil.which("python3") or sys.executable
        self._run([py, "-m", "venv", str(self.venv_dir)], timeout=300)

    def _check_disk_space(self, needed_mb: int = MIN_FREE_DISK_MB) -> None:
        try:
            usage = shutil.disk_usage(str(self.root_dir))
            free_mb = usage.free / (1024 * 1024)
            if free_mb < needed_mb:
                raise RuntimeError(
                    f"Không đủ dung lượng ổ cứng: cần {needed_mb} MB, còn {free_mb:.0f} MB."
                )
        except OSError as exc:
            raise RuntimeError(f"Không thể kiểm tra dung lượng ổ c Stimme: {exc}") from exc

    def install(self, *, cpu_only: bool = True) -> None:
        self.lifecycle.set(VoiceboxServiceState.INSTALLING, "Bắt đầu cài đặt Voicebox...")
        self._notify_startup(VoiceboxServiceState.INSTALLING, "Bắt đầu cài đặt Voicebox...")
        try:
            self._check_disk_space()
            self.ensure_cloned()
            self.state_obj.install_stage = "Tạo môi trường Python"
            self.state_obj.install_progress = 10
            self._notify_startup(VoiceboxServiceState.INSTALLING, "Tạo môi trường Python...")
            self.ensure_venv()

            py = str(self.state_obj.python_exe)
            uv = shutil.which("uv")
            pip = [uv, "pip", "install", "--python", py] if uv else [py, "-m", "pip", "install"]

            self.state_obj.install_stage = "C nâng cấp pip"
            self.state_obj.install_progress = 20
            self._notify_startup(VoiceboxServiceState.INSTALLING, "Nâng cấp pip...")
            self._run([py, "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel"], timeout=600)

            if cpu_only:
                self.state_obj.install_stage = "Cài torch/torchaudio (CPU)"
                self.state_obj.install_progress = 30
                self._notify_startup(VoiceboxServiceState.INSTALLING, "Cài PyTorch CPU (có thể mất vài phút)...")
                self._run([*pip, "torch", "torchaudio", "--index-url", "https://download.pytorch.org/whl/cpu"], timeout=3600)

            req = self.repo_dir / "backend" / "requirements.txt"
            if req.is_file():
                self.state_obj.install_stage = "Cài dependencies Voicebox"
                self.state_obj.install_progress = 50
                self._notify_startup(VoiceboxServiceState.INSTALLING, "Cài thư viện Voicebox...")
                self._run([*pip, "-r", str(req)], timeout=7200)
            else:
                self._run([*pip, "fastapi", "uvicorn[standard]", "sqlalchemy", "pydantic", "soundfile", "numpy", "librosa", "python-multipart", "requests"], timeout=1800)

            self.state_obj.install_stage = "Xong"
            self.state_obj.install_progress = 100
            self.state_obj.add_log("[app] Cài Voicebox xong.")
            self.lifecycle.set(VoiceboxServiceState.READY, "Voicebox đã cài, chưa khởi động.")
            self._notify_startup(VoiceboxServiceState.READY, "Voicebox đã cài, chưa khởi động.")
        except Exception as exc:
            self.lifecycle.set(VoiceboxServiceState.FAILED, "", str(exc))
            self._notify_startup(VoiceboxServiceState.FAILED, "", str(exc))
            raise

    def repair(self) -> None:
        """Repair a broken or incomplete installation."""
        self.lifecycle.set(VoiceboxServiceState.REPAIRING, "Đang kiểm tra và sửa cài đặt...")
        self._notify_startup(VoiceboxServiceState.REPAIRING, "Đang kiểm tra cài đặt...")
        # If venv exists but is broken, remove and recreate.
        if self.state_obj.python_exe.exists() and not self.state_obj.is_installed:
            self.state_obj.add_log("[app] Phát hiện môi trường Python hỏng, đang tạo lại...")
            shutil.rmtree(self.venv_dir, ignore_errors=True)
            self.ensure_venv()
        self.install(cpu_only=True)

    # -- runtime ----------------------------------------------------------

    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def health_ok(self, *, timeout: float = 2.0) -> bool:
        try:
            req = Request(self.base_url + "/health", headers={"Accept": "application/json"})
            with urlopen(req, timeout=timeout) as resp:  # noqa: S310
                body = resp.read().decode("utf-8", errors="replace")
                return resp.status < 500 and ("status" in body.lower() or "ok" in body.lower() or body.strip().startswith("{"))
        except (URLError, OSError, Exception):
            return False

    def _run(self, args: list[str], *, cwd: Path | None = None, timeout: float | None = None) -> subprocess.CompletedProcess[str]:
        self.state_obj.add_log("$ " + " ".join(args))
        proc = subprocess.run(args, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=timeout, check=False)
        out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        for line in out.splitlines()[-80:]:
            self.state_obj.add_log(line)
        if proc.returncode != 0:
            raise RuntimeError(f"Lệnh thất bại ({proc.returncode}): {' '.join(args)}\n{out[-2000:]}")
        return proc

    def start(self, *, install_if_missing: bool = False) -> str:
        """Start Voicebox. Returns base_url when ready."""
        with self._start_lock:
            if self.is_running():
                self.lifecycle.set(VoiceboxServiceState.READY, "Voicebox đã chạy.")
                self._notify_startup(VoiceboxServiceState.READY, "Voicebox đã chạy.")
                return self.base_url
            if self.health_ok():
                self.lifecycle.set(VoiceboxServiceState.READY, "Voicebox đã chạy bên ngoài.")
                self._notify_startup(VoiceboxServiceState.READY, "Voicebox đã chạy bên ngoài.")
                return self.base_url

            # Port conflict detection — only fail if *another* process owns the port.
            if _port_in_use(self.host, self.port):
                self.lifecycle.set(VoiceboxServiceState.FAILED, "", f"Cổng {self.port} đang được sử dụng bởi tiến trình khác.")
                self._notify_startup(VoiceboxServiceState.FAILED, "", f"Cổng {self.port} đã bị chiếm dụng.")
                raise RuntimeError(f"Cổng {self.port} đã được sử dụng bởi tiến trình khác.")

            if not self.state_obj.is_installed:
                if not install_if_missing:
                    self.lifecycle.set(VoiceboxServiceState.NOT_INSTALLED, "Chưa cài Voicebox.")
                    self._notify_startup(VoiceboxServiceState.NOT_INSTALLED, "Chưa cài Voicebox.")
                    raise RuntimeError("Voicebox chưa được cài. Bấm Cài Voicebox trước.")
                self.install(cpu_only=True)

            self.lifecycle.set(VoiceboxServiceState.STARTING, "Đang khởi động Voicebox...")
            self._notify_startup(VoiceboxServiceState.STARTING, "Đang khởi động Voicebox...")

            py = str(self.state_obj.python_exe)
            self.data_dir.mkdir(parents=True, exist_ok=True)
            cmd = [
                py, "-m", "backend.main",
                "--host", self.host,
                "--port", str(self.port),
                "--data-dir", str(self.data_dir),
            ]
            env = os.environ.copy()
            env.setdefault("VOICEBOX_DATA_DIR", str(self.data_dir))
            env.setdefault("VOICEBOX_MODELS_DIR", str(self.data_dir / "models"))
            env.setdefault("PYTHONUNBUFFERED", "1")
            env.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
            env.setdefault("OMP_NUM_THREADS", "4")
            env.setdefault("MKL_NUM_THREADS", "4")
            env.setdefault("NUMEXPR_NUM_THREADS", "4")
            env.setdefault("TOKENIZERS_PARALLELISM", "false")
            self.state_obj.add_log("[app] Starting Voicebox: " + " ".join(cmd))
            self._log_file = open(self.log_path, "ab", buffering=0)
            try:
                self.process = subprocess.Popen(  # noqa: S603
                    cmd,
                    cwd=str(self.repo_dir),
                    env=env,
                    stdout=self._log_file,
                    stderr=subprocess.STDOUT,
                )
            except OSError:
                self._close_log_file()
                raise

            # Wait for health with bounded timeout.
            deadline = time.time() + 120
            last_state = time.time()
            while time.time() < deadline:
                if self.process.poll() is not None:
                    tail = ""
                    try:
                        tail = "\n".join(self.tail_logs(60))
                    except Exception:
                        tail = ""
                    self.process = None
                    self._close_log_file()
                    self.lifecycle.set(VoiceboxServiceState.FAILED, "", f"Voicebox thoát sớm: {tail[-500:]}")
                    self._notify_startup(VoiceboxServiceState.FAILED, "", f"Voicebox thoát sớm: {tail[-500:]}")
                    raise RuntimeError(f"Voicebox thoát sớm.\n{tail[-2000:]}")
                if self.health_ok(timeout=1.5):
                    self.lifecycle.set(VoiceboxServiceState.READY, "Voicebox sẵn sàng.")
                    self._notify_startup(VoiceboxServiceState.READY, "Voicebox sẵn sàng.")
                    self.state_obj.add_log("[app] Voicebox sẵn sàng.")
                    return self.base_url
                # Periodically update detail so UI shows progress.
                if time.time() - last_state > 5:
                    elapsed = int(time.time() - (deadline - 120))
                    self.lifecycle.set(VoiceboxServiceState.STARTING, f"Đang chờ Voicebox sẵn sàng ({elapsed}s)...")
                    self._notify_startup(VoiceboxServiceState.STARTING, f"Đang chờ Voicebox sẵn sàng ({elapsed}s)...")
                    last_state = time.time()
                time.sleep(1.0)

            self.stop()
            self.lifecycle.set(VoiceboxServiceState.FAILED, "", "Voicebox khởi động quá lâu.")
            self._notify_startup(VoiceboxServiceState.FAILED, "", "Voicebox khởi động quá lâu.")
            raise RuntimeError("Voicebox khởi động quá lâu. Kiểm tra log: " + str(self.log_path))

    def ensure_running(self, *, install_if_missing: bool = False) -> str:
        """Ensure Voicebox is running. Auto-installs if missing (when allowed).

        Returns the base_url when ready.
        """
        if self.is_running():
            return self.base_url
        if self.health_ok():
            self.state_obj.add_log("[app] Voicebox đã chạy sẵn (bên ngoài).")
            return self.base_url
        if not self.state_obj.is_installed:
            if not install_if_missing:
                raise RuntimeError("Voicebox chưa được cài. Bấm Cài Voicebox trước.")
            self.state_obj.add_log("[app] Voicebox chưa cài, bắt đầu cài tự động...")
            self.install(cpu_only=True)
        return self.start(install_if_missing=False)

    def stop(self) -> None:
        with self._start_lock:
            proc = self.process
            if proc is None:
                self._close_log_file()
                self.lifecycle.set(VoiceboxServiceState.STOPPED, "Voicebox đã dừng.")
                self._notify_startup(VoiceboxServiceState.STOPPED, "Voicebox đã dừng.")
                return
            if proc.poll() is not None:
                self.process = None
                self._close_log_file()
                self.lifecycle.set(VoiceboxServiceState.STOPPED, "Voicebox đã dừng.")
                self._notify_startup(VoiceboxServiceState.STOPPED, "Voicebox đã dừng.")
                return
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired as exc:
                    raise RuntimeError(
                        f"Không dừng được Voicebox process (PID {proc.pid})."
                    ) from exc
            self.process = None
            self._close_log_file()
            self.lifecycle.set(VoiceboxServiceState.STOPPED, "Voicebox đã dừng.")
            self._notify_startup(VoiceboxServiceState.STOPPED, "Voicebox đã dừng.")
            self.state_obj.add_log("[app] Đã dừng Voicebox.")

    def _close_log_file(self) -> None:
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None

    def tail_logs(self, limit: int = 80) -> list[str]:
        if self.log_path.exists():
            try:
                lines = self.log_path.read_text(errors='replace').splitlines()[-limit:]
                if lines:
                    return lines
            except Exception:
                pass
        return list(self.state_obj.log_tail)[-limit:]
