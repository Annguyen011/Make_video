from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from free_video_studio.application.assets import AssetService
from free_video_studio.config import AppConfig
from free_video_studio.domain.errors import StudioError
from free_video_studio.domain.models import AssetKind, SourceType
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout
from tests.fixtures.media import has_ffmpeg, make_clip


@pytest.fixture()
def service(migrated_config: AppConfig, db: Database) -> AssetService:
    layout = WorkspaceLayout(migrated_config.workspace_dir).ensure()
    return AssetService(db, layout, migrated_config)


def _image_file(tmp_path: Path, color=(0, 100, 200)) -> Path:
    p = tmp_path / "input.png"
    Image.new("RGB", (80, 40), color).save(p)
    return p


def test_import_image_stores_normalized_copy(service: AssetService, tmp_path: Path) -> None:
    src = _image_file(tmp_path)
    original = src.read_bytes()
    asset = service.import_file(src)
    assert asset.kind == AssetKind.IMAGE.value
    assert asset.absolute_path.is_file()
    assert asset.absolute_path.suffix == ".png"
    assert len(asset.sha256) == 64
    assert (asset.width, asset.height) == (80, 40)
    assert asset.origin_meta["original_filename"] == "input.png"
    assert src.read_bytes() == original  # never modified
    assert service.get(asset.id).id == asset.id


def test_import_dedupes_same_content(service: AssetService, tmp_path: Path) -> None:
    src = _image_file(tmp_path)
    a = service.import_file(src)
    b = service.import_file(src)
    assert a.id == b.id


def test_import_video(service: AssetService, tmp_path: Path) -> None:
    if not has_ffmpeg():
        pytest.skip("ffmpeg missing")
    clip = make_clip(tmp_path / "clip.mp4", width=160, height=284, duration=1)
    asset = service.import_file(clip)
    assert asset.kind == AssetKind.VIDEO.value
    assert asset.duration_ms and asset.duration_ms > 0


def test_symlink_import_rejected(service: AssetService, tmp_path: Path) -> None:
    src = _image_file(tmp_path)
    link = tmp_path / "link.png"
    link.symlink_to(src)
    with pytest.raises(StudioError):
        service.import_file(link)


def test_missing_asset_file_detected(service: AssetService, tmp_path: Path) -> None:
    asset = service.import_file(_image_file(tmp_path))
    asset.absolute_path.unlink()
    with pytest.raises(StudioError):
        service.get(asset.id)


def test_delete_unreferenced_asset(service: AssetService, tmp_path: Path) -> None:
    asset = service.import_file(_image_file(tmp_path))
    service.delete(asset.id)
    with pytest.raises(StudioError):
        service.get(asset.id)
    assert not asset.absolute_path.exists()


def test_register_generated_file(service: AssetService, tmp_path: Path) -> None:
    if not has_ffmpeg():
        pytest.skip("ffmpeg missing")
    target = service.layout.asset_dir("video") / "generated.mp4"
    target.parent.mkdir(parents=True, exist_ok=True)
    make_clip(target, width=160, height=284, duration=1)
    dto = service.register_generated_file(
        target, kind=AssetKind.VIDEO, source_type=SourceType.TEST_FIXTURE
    )
    assert dto.kind == "video"
    assert dto.source_type == SourceType.TEST_FIXTURE.value
    assert dto.width == 160
