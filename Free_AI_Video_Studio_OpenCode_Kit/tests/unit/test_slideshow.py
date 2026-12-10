from __future__ import annotations

from pathlib import Path

import pytest

from free_video_studio.domain.models import AssetRole, VisualMode
from free_video_studio.infrastructure.providers.base import ResolvedVideoRequest
from free_video_studio.infrastructure.providers.slideshow import LocalSlideshowProvider
from tests.fixtures.media import has_ffmpeg

pytestmark = pytest.mark.skipif(not has_ffmpeg(), reason="ffmpeg/ffprobe không có")


def _make_png(path: Path, color=(40, 120, 200), size=(320, 240)) -> Path:
    from PIL import Image

    img = Image.new("RGB", size, color)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def test_local_slideshow_creates_real_video(tmp_path: Path) -> None:
    img = _make_png(tmp_path / "in.png", color=(40, 120, 200), size=(320, 240))
    provider = LocalSlideshowProvider()
    req = ResolvedVideoRequest(
        mode=VisualMode.I2V,
        prompt="local test",
        width=360,
        height=640,
        fps=24.0,
        duration_ms=1500,
        seed=7,
        asset_paths={AssetRole.START_IMAGE.value: [img]},
        profile_id=provider.provider_id,
    )
    provider.validate(req)
    sub = provider.submit(req, work_dir=tmp_path / "work")
    snap = provider.status(sub.external_id)
    assert snap.state == "completed"
    result = provider.fetch_result(sub.external_id, tmp_path / "work" / "result")
    assert result.files
    out = result.files[0]
    assert out.is_file()
    assert out.stat().st_size > 1000
    # verify it's a real video
    from free_video_studio.infrastructure.media.ffmpeg import validate_final
    info = validate_final(out)
    assert info.width == 360
    assert info.height == 640
    assert info.duration_ms >= 1200
