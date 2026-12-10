from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest
from PIL import Image

from free_video_studio.application.services import Services, build_services
from free_video_studio.config import AppConfig
from free_video_studio.domain.errors import StudioError
from free_video_studio.domain.models import AssetRole
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout
from tests.fixtures.fake_provider import FakeVideoProvider

V3_COLUMNS = [
    "scene_name", "mode", "prompt", "start_image", "end_image", "subject_image", "background_image",
    "source_video", "motion_video", "reference_images_json", "narration_text",
    "voice_profile_id", "provider", "aspect_ratio", "duration_ms", "seed",
]


def make_csv(rows: list[dict], columns: list[str] = V3_COLUMNS) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in columns})
    return buf.getvalue()


@pytest.fixture()
def services(migrated_config: AppConfig, db: Database, tmp_path: Path) -> Services:
    layout = WorkspaceLayout(migrated_config.workspace_dir).ensure()
    svc = build_services(migrated_config, layout, db)
    svc.providers.register_video(FakeVideoProvider(tmp_path))
    return svc


@pytest.fixture()
def import_root(tmp_path: Path) -> Path:
    root = tmp_path / "import"
    (root / "images").mkdir(parents=True)
    Image.new("RGB", (64, 64), (10, 20, 30)).save(root / "images" / "a.png")
    Image.new("RGB", (64, 64), (30, 20, 10)).save(root / "images" / "b.png")
    return root


def test_preview_valid_csv(services: Services, import_root: Path) -> None:
    text = make_csv(
        [
            {"scene_name": "Cảnh 1", "mode": "i2v", "prompt": "Một cảnh đẹp",
             "start_image": "images/a.png", "provider": "auto", "aspect_ratio": "9:16", "seed": 11},
            {"scene_name": "Cảnh 2", "mode": "i2v", "prompt": "Cảnh khác",
             "start_image": "images/b.png", "provider": "auto", "aspect_ratio": "9:16", "seed": 12},
        ]
    )
    rows = services.batch.preview_csv(text, import_root)
    assert len(rows) == 2
    assert all(r.valid for r in rows), [r.errors for r in rows]


def test_preview_keeps_character_and_background_images_separate(
    services: Services, import_root: Path
) -> None:
    rows = services.batch.preview_csv(
        make_csv(
            [
                {
                    "scene_name": "Cảnh tham chiếu",
                    "mode": "t2v",
                    "prompt": "Nhân vật trong bối cảnh",
                    "subject_image": "images/a.png",
                    "background_image": "images/b.png",
                }
            ]
        ),
        import_root,
    )
    assert rows[0].valid, rows[0].errors
    assert rows[0].role_paths[AssetRole.SUBJECT_IMAGE] == ["images/a.png"]
    assert rows[0].role_paths[AssetRole.REFERENCE_IMAGE] == ["images/b.png"]


def test_preview_reports_bad_rows(services: Services, import_root: Path) -> None:
    text = make_csv(
        [
            {"scene_name": "ok", "mode": "t2v", "prompt": "prompt ok", "aspect_ratio": "9:16", "seed": 1},
            {"scene_name": "badmode", "mode": "zzz", "prompt": "prompt"},
            {"scene_name": "missing", "mode": "i2v", "prompt": "prompt",
             "start_image": "images/nope.png"},
            {"scene_name": "traversal", "mode": "i2v", "prompt": "prompt",
             "start_image": "../etc/passwd"},
            {"scene_name": "noprompt", "mode": "t2v", "prompt": ""},
        ]
    )
    rows = services.batch.preview_csv(text, import_root)
    assert rows[0].valid
    assert not rows[1].valid and any("Mode" in e for e in rows[1].errors)
    assert not rows[2].valid
    assert not rows[3].valid
    assert not rows[4].valid and any("prompt" in e for e in rows[4].errors)


def test_legacy_csv_maps_image_to_start(services: Services, import_root: Path) -> None:
    text = (
        "image,prompt,negative_prompt,mode,provider_id,aspect_ratio,preset,native_duration_ms,seed,export_preset\n"
        'images/a.png,"legacy prompt",,i2v,auto,9:16,draft,,5,shorts1080\n'
    )
    rows = services.batch.preview_csv(text, import_root)
    assert rows[0].valid
    assert rows[0].role_paths


def test_voice_sample_path_rejected(services: Services, import_root: Path) -> None:
    text = make_csv(
        [{"scene_name": "v", "mode": "t2v", "prompt": "prompt",
          "voice_profile_id": "voices/sample.wav"}]
    )
    rows = services.batch.preview_csv(text, import_root)
    assert not rows[0].valid
    assert any("voice_profile_id" in e for e in rows[0].errors)


def test_enqueue_creates_batch_tasks(services: Services, import_root: Path) -> None:
    text = make_csv(
        [
            {"scene_name": "Cảnh 1", "mode": "i2v", "prompt": "prompt 1",
             "start_image": "images/a.png", "aspect_ratio": "9:16", "seed": 1},
            {"scene_name": "Cảnh 2", "mode": "i2v", "prompt": "prompt 2",
             "start_image": "images/b.png", "aspect_ratio": "9:16", "seed": 2},
        ]
    )
    rows = services.batch.preview_csv(text, import_root)
    result = services.batch.enqueue("Lô thử", rows)
    assert result.rows_valid == 2
    tasks = services.queue.list_tasks(batch_id=result.id)
    assert len(tasks) == 2
    assert all(t.kind == "VIDEO_GEN" for t in tasks)


def test_preview_json_array(services: Services, import_root: Path) -> None:
    payload = [
        {"scene_name": "j1", "mode": "i2v", "prompt": "json",
         "start_image": "images/a.png", "aspect_ratio": "9:16", "seed": 3}
    ]
    rows = services.batch.preview_json(json.dumps(payload), import_root)
    assert rows[0].valid


def test_over_limit_rejected(services: Services, import_root: Path) -> None:
    rows = [{"scene_name": f"r{i}", "mode": "t2v", "prompt": "p", "seed": i} for i in range(31)]
    with pytest.raises(StudioError):
        services.batch.preview_csv(make_csv(rows), import_root)
