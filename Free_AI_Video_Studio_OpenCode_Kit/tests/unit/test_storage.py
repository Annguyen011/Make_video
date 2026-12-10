from __future__ import annotations

from pathlib import Path

import pytest

from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.infrastructure.storage.atomic import atomic_write_text, sha256_file
from free_video_studio.infrastructure.storage.paths import (
    WorkspaceLayout,
    resolve_import_path,
)


def test_workspace_layout_creates_directories(tmp_path: Path) -> None:
    layout = WorkspaceLayout(tmp_path).ensure()
    assert (tmp_path / "assets" / "images").is_dir()
    assert (tmp_path / "exports").is_dir()
    assert layout.db_path == tmp_path / "studio.sqlite3"


def test_relative_resolution_rejects_traversal(tmp_path: Path) -> None:
    layout = WorkspaceLayout(tmp_path).ensure()
    with pytest.raises(StudioError) as exc:
        layout.resolve("../escape.txt")
    assert exc.value.code == ErrorCode.PATH_UNSAFE
    with pytest.raises(StudioError):
        layout.resolve("/etc/passwd")


def test_symlink_escape_rejected(tmp_path: Path) -> None:
    layout = WorkspaceLayout(tmp_path / "ws").ensure()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = layout.root / "assets" / "escape"
    link.symlink_to(outside)
    with pytest.raises(StudioError):
        layout.resolve("assets/escape/secret.txt")


def test_import_path_requires_relative_inside_root(tmp_path: Path) -> None:
    root = tmp_path / "import"
    root.mkdir()
    (root / "a.png").write_bytes(b"x")
    assert resolve_import_path(root, "a.png") == (root / "a.png").resolve()
    with pytest.raises(StudioError):
        resolve_import_path(root, "../a.png")
    with pytest.raises(StudioError):
        resolve_import_path(root, str(root / "a.png"))


def test_atomic_write_and_hash(tmp_path: Path) -> None:
    target = tmp_path / "deep" / "file.txt"
    atomic_write_text(target, "nội dung tiếng Việt")
    assert target.read_text(encoding="utf-8") == "nội dung tiếng Việt"
    assert len(sha256_file(target)) == 64
    assert not list(target.parent.glob("*.part"))
