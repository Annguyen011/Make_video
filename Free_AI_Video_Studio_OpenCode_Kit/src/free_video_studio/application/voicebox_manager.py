"""Manage a local Voicebox backend as an app-owned subprocess.

Goal: user runs Make_video only; Make_video can download/install/start Voicebox.
This is best-effort and fully local. Heavy ML dependencies are installed only
after the user explicitly clicks install.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.request import Request, urlopen

DEFAULT_VOICEBOX_REPO = "https://github.com/jamiepine/voicebox.git"
DEFAULT_VOICEBOX_REF = "main"


def _venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


@dataclass
class VoiceboxInstallState:
    repo_dir: Path
    venv_dir: Path
    log_tail: list[str] = field(default_factory=list)

    @property
    def python_exe(self) -> Path:
        return _venv_python(self.venv_dir)

    @property
    def is_cloned(self) -> bool:
        return (self.repo_dir / "backend" / "main.py").is_file()

    @property
    def is_installed(self) -> bool:
        return self.python_exe.is_file() and self.is_cloned

    def add_log(self, line: str) -> None:
        line = (line or "").rstrip()
        if not line:
            return
        self.log_tail.append(line)
        if len(self.log_tail) > 400:
            self.log_tail = self.log_tail[-400:]


class VoiceboxManager:
    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.repo_dir = self.root_dir / "voicebox"
        self.venv_dir = self.root_dir / "venv"
        self.data_dir = self.root_dir / "data"
        self.state = VoiceboxInstallState(repo_dir=self.repo_dir, venv_dir=self.venv_dir)
        self.process: subprocess.Popen[str] | None = None
        self.port = 17493
        self.host = "127.0.0.1"
        self.log_path = self.root_dir / "voicebox.log"
        self._log_file = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def _run(self, args: list[str], *, cwd: Path | None = None, timeout: float | None = None) -> subprocess.CompletedProcess[str]:
        self.state.add_log("$ " + " ".join(args))
        proc = subprocess.run(args, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=timeout, check=False)
        out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        for line in out.splitlines()[-80:]:
            self.state.add_log(line)
        if proc.returncode != 0:
            raise RuntimeError(f"Lệnh thất bại ({proc.returncode}): {' '.join(args)}\n{out[-2000:]}")
        return proc

    def ensure_cloned(self, repo_url: str = DEFAULT_VOICEBOX_REPO) -> None:
        if self.state.is_cloned:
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
        # Prefer bundled source shipped with Make_video (no extra download needed).
        bundled = Path(__file__).resolve().parents[3] / "third_party" / "voicebox"
        if (bundled / "backend" / "main.py").is_file():
            if not self.repo_dir.exists():
                shutil.copytree(bundled, self.repo_dir, ignore=shutil.ignore_patterns('.git', '__pycache__', '.venv', 'node_modules'))
            self.state.add_log(f"[app] Dùng Voicebox có sẵn trong Make_video: {bundled}")
            return
        self.state.add_log("[app] Không có Voicebox đi kèm; tải source upstream theo yêu cầu cài đặt.")
        git = shutil.which("git")
        if not git:
            raise RuntimeError("Cần git để tải Voicebox. Hãy cài git rồi thử lại.")
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self._run([git, "clone", "--depth", "1", repo_url, str(self.repo_dir)], timeout=600)

    def ensure_venv(self) -> None:
        if self.state.python_exe.is_file():
            return
        py = shutil.which("python3") or sys.executable
        self._run([py, "-m", "venv", str(self.venv_dir)], timeout=300)

    def install(self, *, cpu_only: bool = True) -> None:
        self.ensure_cloned()
        self.ensure_venv()
        py = str(self.state.python_exe)
        uv = shutil.which("uv")
        if uv:
            pip = [uv, "pip", "install", "--python", py]
        else:
            pip = [py, "-m", "pip", "install"]
        self._run([py, "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel"], timeout=600)
        # Install torch first for CPU to avoid huge CUDA downloads by default.
        if cpu_only:
            self._run([*pip, "torch", "torchaudio", "--index-url", "https://download.pytorch.org/whl/cpu"], timeout=3600)
        req = self.repo_dir / "backend" / "requirements.txt"
        if req.is_file():
            self._run([*pip, "-r", str(req)], timeout=7200)
        else:
            self._run([*pip, "fastapi", "uvicorn[standard]", "sqlalchemy", "pydantic", "soundfile", "numpy", "librosa", "python-multipart", "requests"], timeout=1800)
        self.state.add_log("[app] Cài Voicebox xong.")

    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def health_ok(self, *, timeout: float = 2.0) -> bool:
        try:
            req = Request(self.base_url + "/health", headers={"Accept": "application/json"})
            with urlopen(req, timeout=timeout) as resp:  # noqa: S310
                body = resp.read().decode("utf-8", errors="replace")
                return resp.status < 500 and ("status" in body.lower() or "ok" in body.lower() or body.strip().startswith("{"))
        except Exception:
            return False

    def start(self) -> None:
        if self.is_running():
            return
        if self.health_ok():
            self.state.add_log("[app] Voicebox đã chạy sẵn.")
            return
        if not self.state.is_installed:
            raise RuntimeError("Voicebox chưa được cài. Bấm Cài Voicebox trước.")
        py = str(self.state.python_exe)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            py, "-m", "backend.main",
            "--host", self.host,
            "--port", str(self.port),
            "--data-dir", str(self.data_dir),
        ]
        env = os.environ.copy()
        # Isolate Voicebox data inside Make_video workspace tools dir.
        env.setdefault("VOICEBOX_DATA_DIR", str(self.data_dir))
        env.setdefault("VOICEBOX_MODELS_DIR", str(self.data_dir / "models"))
        env.setdefault("PYTHONUNBUFFERED", "1")
        # Avoid telemetry / accidental remote behavior.
        env.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        # CPU-only stability on this machine (4c/8t i7-8650U): avoid thread oversubscription.
        env.setdefault("OMP_NUM_THREADS", "4")
        env.setdefault("MKL_NUM_THREADS", "4")
        env.setdefault("NUMEXPR_NUM_THREADS", "4")
        env.setdefault("TOKENIZERS_PARALLELISM", "false")
        self.state.add_log("[app] Starting Voicebox: " + " ".join(cmd))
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
        # wait for health
        deadline = time.time() + 120
        while time.time() < deadline:
            if self.process.poll() is not None:
                tail = ""
                try:
                    tail = "\n".join(self.tail_logs(60))
                except Exception:
                    tail = ""
                self.process = None
                self._close_log_file()
                raise RuntimeError("Voicebox thoát sớm.\n" + tail[-2000:])
            if self.health_ok(timeout=1.5):
                self.state.add_log("[app] Voicebox sẵn sàng.")
                return
            time.sleep(1.0)
        self.stop()
        raise RuntimeError("Voicebox khởi động quá lâu. Kiểm tra log: " + str(self.log_path))

    def ensure_running(self) -> str:
        """Return the service URL; installation is a separate explicit action."""
        if self.is_running():
            return self.base_url
        if self.health_ok():
            self.state.add_log("[app] Voicebox đã chạy sẵn (bên ngoài).")
            return self.base_url
        if not self.state.is_installed:
            raise RuntimeError("Voicebox chưa được cài. Bấm Cài Voicebox trước.")
        self.start()
        return self.base_url

    def stop(self) -> None:
        proc = self.process
        if proc is None:
            self._close_log_file()
            return
        if proc.poll() is not None:
            self.process = None
            self._close_log_file()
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
        self.state.add_log("[app] Đã dừng Voicebox.")

    def _close_log_file(self) -> None:
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None

    def tail_logs(self, limit: int = 80) -> list[str]:
        # include file tail if exists
        if self.log_path.exists():
            try:
                lines = self.log_path.read_text(errors='replace').splitlines()[-limit:]
                if lines:
                    return lines
            except Exception:
                pass
        return list(self.state.log_tail)[-limit:]
