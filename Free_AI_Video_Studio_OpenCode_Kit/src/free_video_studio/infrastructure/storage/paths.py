"""Workspace layout and safe path resolution.

Every persisted path is relative to the workspace root. Resolution rejects
absolute paths, ``..`` traversal and symlinks escaping the root.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...domain.errors import ErrorCode, StudioError, err


@dataclass(frozen=True)
class WorkspaceLayout:
    root: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", Path(self.root).expanduser().resolve())

    def ensure(self) -> "WorkspaceLayout":
        for sub in (
            "assets/images",
            "assets/videos",
            "assets/audio",
            "assets/evidence",
            "assets/control",
            "assets/subtitles",
            "assets/manifests",
            "projects",
            "jobs",
            "assemblies",
            "exports",
            "logs",
            "backups",
            "handoffs",
            "voice",
            "cache",
        ):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        return self

    @property
    def db_path(self) -> Path:
        return self.root / "studio.sqlite3"

    def asset_dir(self, kind: str) -> Path:
        mapping = {
            "image": "assets/images",
            "video": "assets/videos",
            "audio": "assets/audio",
            "evidence": "assets/evidence",
            "control": "assets/control",
            "subtitle": "assets/subtitles",
            "manifest": "assets/manifests",
        }
        return self.root / mapping.get(kind, "assets")

    def relative(self, path: Path | str) -> str:
        p = Path(path)
        if not p.is_absolute():
            p = (self.root / p)
        resolved = p.resolve()
        if not _is_within(resolved, self.root):
            raise err(
                ErrorCode.PATH_UNSAFE,
                "Đường dẫn nằm ngoài workspace.",
                "Chỉ dùng đường dẫn tương đối trong workspace.",
            )
        return resolved.relative_to(self.root).as_posix()

    def resolve(self, relative_path: str | Path) -> Path:
        p = Path(relative_path)
        if p.is_absolute():
            raise err(
                ErrorCode.PATH_UNSAFE,
                "Không chấp nhận đường dẫn tuyệt đối.",
                "Dùng đường dẫn tương đối trong workspace.",
            )
        if ".." in p.parts:
            raise err(
                ErrorCode.PATH_UNSAFE,
                "Đường dẫn chứa '..' không được phép.",
                "Chọn tệp trong workspace.",
            )
        resolved = (self.root / p).resolve()
        if not _is_within(resolved, self.root):
            raise err(
                ErrorCode.PATH_UNSAFE,
                "Đường dẫn vượt ra ngoài workspace (symlink?).",
                "Chọn tệp trong workspace.",
            )
        return resolved


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def resolve_import_path(root: Path, relative: str) -> Path:
    """Resolve a user-provided import path strictly under ``root``."""
    if not relative or relative.strip() == "":
        raise StudioError(ErrorCode.INVALID_INPUT, "Thiếu đường dẫn tệp.")
    p = Path(relative)
    if p.is_absolute() or p.drive:
        raise err(
            ErrorCode.PATH_UNSAFE,
            "Đường dẫn nhập phải là tương đối so với thư mục đã chọn.",
            "Chọn thư mục nhập và dùng đường dẫn tương đối.",
        )
    if ".." in p.parts:
        raise err(ErrorCode.PATH_UNSAFE, "Đường dẫn nhập chứa '..'.", "Sửa lại đường dẫn.")
    root = Path(root).expanduser().resolve()
    target = (root / p).resolve()
    if not _is_within(target, root):
        raise err(
            ErrorCode.PATH_UNSAFE,
            "Đường dẫn nhập trỏ ra ngoài thư mục cho phép.",
            "Chọn tệp nằm trong thư mục nhập.",
        )
    return target
