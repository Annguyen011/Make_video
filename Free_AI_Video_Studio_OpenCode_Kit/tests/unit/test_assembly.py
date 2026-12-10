from __future__ import annotations

from pathlib import Path

import pytest

from free_video_studio.application.assembly import (
    AssemblyItemInput,
    AssemblyOptions,
    AssemblyService,
)
from free_video_studio.application.assets import AssetService
from free_video_studio.config import AppConfig
from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.media.ffmpeg import snapshot_frame
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout
from tests.fixtures.media import has_ffmpeg, make_clip, make_tone

pytestmark = pytest.mark.skipif(not has_ffmpeg(), reason="ffmpeg/ffprobe không có")


@pytest.fixture()
def services(migrated_config: AppConfig, db: Database):
    layout = WorkspaceLayout(migrated_config.workspace_dir).ensure()
    assets = AssetService(db, layout, migrated_config)
    assembly = AssemblyService(db, layout, migrated_config, assets)
    return assets, assembly


def _center(path: Path) -> tuple[int, int, int]:
    from PIL import Image

    img = Image.open(path).convert("RGB")
    return img.getpixel((img.width // 2, img.height // 2))


def _dominant(path: Path) -> str:
    r, g, b = _center(path)
    if r >= g and r >= b:
        return "red"
    if g >= r and g >= b:
        return "green"
    return "blue"


def test_compose_three_clips_reorder_and_trim(services, tmp_path: Path) -> None:
    assets, assembly = services
    red = assets.import_file(make_clip(tmp_path / "red.mp4", color="red", duration=1))
    green = assets.import_file(make_clip(tmp_path / "green.mp4", color="green", duration=1))
    blue = assets.import_file(make_clip(tmp_path / "blue.mp4", color="blue", duration=1))
    result = assembly.render(
        [
            AssemblyItemInput(asset_id=blue.id),
            AssemblyItemInput(asset_id=red.id, in_ms=200, out_ms=900),
            AssemblyItemInput(asset_id=green.id),
        ],
        AssemblyOptions(width=180, height=320, fps=30),
    )
    assert abs(result.duration_ms - (1000 + 700 + 1000)) < 350
    assert result.final_asset.kind == "video"
    frame0 = snapshot_frame(result.final_asset.absolute_path, tmp_path / "f0.png", at_ms=300)
    assert _dominant(frame0) == "blue"
    frame1 = snapshot_frame(result.final_asset.absolute_path, tmp_path / "f1.png", at_ms=1300)
    assert _dominant(frame1) == "red"
    assert result.manifest_path.is_file()


def test_music_requires_rights(services, tmp_path: Path) -> None:
    assets, assembly = services
    clip = assets.import_file(make_clip(tmp_path / "c.mp4", duration=1))
    music = assets.import_file(make_tone(tmp_path / "m.wav", duration=1))
    with pytest.raises(StudioError) as exc:
        assembly.render(
            [AssemblyItemInput(asset_id=clip.id)],
            AssemblyOptions(width=180, height=320, music_asset_id=music.id),
        )
    assert exc.value.code == ErrorCode.AUDIO_RIGHTS_UNVERIFIED
    result = assembly.render(
        [AssemblyItemInput(asset_id=clip.id)],
        AssemblyOptions(
            width=180,
            height=320,
            music_asset_id=music.id,
            music_rights_approved=True,
        ),
    )
    assert result.no_music_asset is not None
    assert result.no_music_asset.id != result.final_asset.id


def test_narration_too_long_not_cut(services, tmp_path: Path) -> None:
    assets, assembly = services
    clip = assets.import_file(make_clip(tmp_path / "c.mp4", duration=1))
    voice = assets.import_file(make_tone(tmp_path / "v.wav", duration=2))
    with pytest.raises(StudioError) as exc:
        assembly.render(
            [AssemblyItemInput(asset_id=clip.id, narration_asset_id=voice.id)],
            AssemblyOptions(width=180, height=320),
        )
    assert exc.value.code == ErrorCode.SPEECH_TOO_LONG


def test_narration_short_is_padded(services, tmp_path: Path) -> None:
    assets, assembly = services
    clip = assets.import_file(make_clip(tmp_path / "c.mp4", duration=2))
    voice = assets.import_file(make_tone(tmp_path / "v.wav", duration=1))
    result = assembly.render(
        [AssemblyItemInput(asset_id=clip.id, narration_asset_id=voice.id)],
        AssemblyOptions(width=180, height=320),
    )
    assert result.duration_ms > 1500
    assert result.info.audio is not None
