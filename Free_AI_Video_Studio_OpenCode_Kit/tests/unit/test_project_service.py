from __future__ import annotations

from pathlib import Path

import pytest

from free_video_studio.application.services import Services, build_services
from free_video_studio.config import AppConfig
from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import AssetRole, TaskState, VisualMode
from free_video_studio.domain.project import ExportConfig, ProjectInput
from free_video_studio.domain.scene import SceneInput
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout
from tests.fixtures.fake_provider import FakeVideoProvider


@pytest.fixture()
def services(migrated_config: AppConfig, db: Database) -> Services:
    layout = WorkspaceLayout(migrated_config.workspace_dir).ensure()
    return build_services(migrated_config, layout, db)


def _project() -> ProjectInput:
    return ProjectInput(
        title="Dự án thử",
        scenes=[
            SceneInput(mode=VisualMode.T2V, prompt="cảnh một"),
            SceneInput(mode=VisualMode.T2V, prompt="cảnh hai"),
        ],
        export=ExportConfig(width=320, height=568),
    )


def test_create_and_get(services: Services) -> None:
    project = _project()
    dto = services.projects.create(project)
    assert dto.id == project.id
    assert dto.revision == 1
    assert len(dto.input.scenes) == 2
    assert services.projects.get(project.id).title == "Dự án thử"


def test_enqueue_without_engine_blocked(services: Services) -> None:
    project = _project()
    services.projects.create(project)
    with pytest.raises(StudioError) as exc:
        services.projects.enqueue(project.id)
    assert exc.value.code == ErrorCode.UNSUPPORTED_MODE
    assert services.queue.list_tasks(project_id=project.id) == []


def test_enqueue_creates_dag(services: Services, tmp_path: Path) -> None:
    services.providers.register_video(FakeVideoProvider(tmp_path))
    project = _project()
    services.projects.create(project)
    created = services.projects.enqueue(project.id)
    assert "compose" in created and "qa" in created and "export" in created
    tasks = services.queue.list_tasks(project_id=project.id)
    kinds = {t.kind for t in tasks}
    assert {"VIDEO_GEN", "COMPOSE", "QA", "EXPORT"} <= kinds
    assert services.projects.get(project.id).state == "QUEUED"


def test_update_bumps_revision_and_cancels_stale(services: Services, tmp_path: Path) -> None:
    services.providers.register_video(FakeVideoProvider(tmp_path))
    project = _project()
    services.projects.create(project)
    services.projects.enqueue(project.id)
    changed = project.model_copy(deep=True)
    changed.scenes[0].prompt = "cảnh một đã sửa"
    dto = services.projects.update(project.id, changed)
    assert dto.revision == 2
    tasks = services.queue.list_tasks(project_id=project.id)
    other_scene = project.scenes[1].id
    untouched = [t for t in tasks if t.scene_id == other_scene]
    assert untouched and all(t.state == TaskState.QUEUED.value for t in untouched)
    invalidated = [t for t in tasks if t.scene_id != other_scene]
    assert invalidated
    assert all(t.state == TaskState.CANCELLED.value for t in invalidated)
    assert all(
        t.state == TaskState.CANCELLED.value for t in tasks if t.kind in ("COMPOSE", "QA", "EXPORT")
    )


def test_import_example_project(services: Services, tmp_path: Path) -> None:
    from PIL import Image

    root = tmp_path / "import"
    (root / "media").mkdir(parents=True)
    Image.new("RGB", (64, 64), (1, 2, 3)).save(root / "media" / "scene03.jpg")
    Image.new("RGB", (64, 64), (4, 5, 6)).save(root / "media" / "character.jpg")
    Image.new("RGB", (64, 64), (7, 8, 9)).save(root / "media" / "background.jpg")
    data = {
        "schema_version": 3,
        "title": "Một ngày năm 2003",
        "free_only": True,
        "publish": False,
        "export": {
            "aspect_ratio": "9:16",
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "music_mode": "none",
            "subtitles": True,
        },
        "scenes": [
            {
                "name": "Cảnh 1",
                "mode": "t2v",
                "prompt": "làng quê",
                "assets": {
                    "subject_image": ["media/character.jpg"],
                    "background_image": ["media/background.jpg"],
                },
            },
            {
                "name": "Cảnh 3",
                "mode": "i2v",
                "prompt": "dolly",
                "assets": {"start_image": ["media/scene03.jpg"]},
            },
        ],
    }
    parsed = services.projects.project_from_import(data, root)
    assert len(parsed.scenes) == 2
    assert parsed.scenes[0].asset_roles[AssetRole.SUBJECT_IMAGE]
    assert parsed.scenes[0].asset_roles[AssetRole.REFERENCE_IMAGE]
    assert parsed.scenes[1].asset_roles[AssetRole.START_IMAGE]
    assert parsed.free_only is True and parsed.publish is False


def test_import_rejects_publish_true(services: Services, tmp_path: Path) -> None:
    with pytest.raises(StudioError):
        services.projects.project_from_import(
            {"free_only": True, "publish": True, "export": {}, "scenes": []}, tmp_path
        )


def test_import_rejects_traversal(services: Services, tmp_path: Path) -> None:
    data = {
        "free_only": True,
        "publish": False,
        "export": {"aspect_ratio": "9:16", "width": 1080, "height": 1920, "fps": 30,
                   "music_mode": "none", "subtitles": True},
        "scenes": [
            {"mode": "i2v", "prompt": "x", "assets": {"start_image": ["../secret.png"]}}
        ],
    }
    with pytest.raises(StudioError):
        services.projects.project_from_import(data, tmp_path)
