from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from free_video_studio.application.services import Services
from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import AssetRole, TaskKind, TaskState, VisualMode
from free_video_studio.domain.scene import SceneInput
from tests.fixtures.media import has_ffmpeg, make_clip


def _image(tmp_path: Path) -> Path:
    path = tmp_path / "subject.png"
    Image.new("RGB", (64, 64), (90, 20, 30)).save(path)
    return path


def test_flow_handoff_roundtrip(services: Services, tmp_path: Path) -> None:
    if not has_ffmpeg():
        pytest.skip("ffmpeg missing")
    image_asset = services.assets.import_file(_image(tmp_path))
    scene = SceneInput(
        mode=VisualMode.I2V,
        prompt="Một con đường làng, nắng nhẹ",
        motion_prompt="Máy quay tiến chậm, lá cây lay động",
        asset_roles={AssetRole.START_IMAGE: [image_asset.id]},
    )
    task = services.queue.enqueue(
        TaskKind.FLOW_HANDOFF, {"scene": scene.model_dump(mode="json")}
    )
    services.worker.tick()
    waiting = services.queue.get(task.id)
    assert waiting.state == TaskState.WAITING_EXTERNAL.value

    data = services.handoff.get(task.id)
    package = services.layout.root / data["package_path"]
    prompt = (package / "prompt.txt").read_text(encoding="utf-8")
    assert "Máy quay tiến chậm" in prompt
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["provider_claim"] == "google_flow_user_declared"
    assert manifest["official_url"].startswith("https://labs.google")
    assert manifest["media"] and (package / manifest["media"][0]["file"]).is_file()

    with pytest.raises(StudioError) as exc:
        services.handoff.import_result(task.id, _image(tmp_path))
    assert exc.value.code == ErrorCode.FLOW_IMPORT_INVALID

    clip = make_clip(tmp_path / "from_flow.mp4", duration=1)
    asset = services.handoff.import_result(task.id, clip)
    assert asset.kind == "video"
    assert asset.source_type == "external_manual"
    assert asset.origin_meta["provider_claim"] == "google_flow_user_declared"
    services.handoff.complete_import(task.id, asset.id, services.queue)
    done = services.queue.get(task.id)
    assert done.state == TaskState.SUCCEEDED.value
    assert done.effective_json["origin"] == "external_manual"
