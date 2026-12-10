from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import select

from free_video_studio.application.services import Services, build_services
from free_video_studio.config import AppConfig
from free_video_studio.domain.models import TaskKind, TaskState, VisualMode
from free_video_studio.domain.scene import SceneInput
from free_video_studio.infrastructure.db.models import TaskOutput
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout
from tests.fixtures.fake_provider import FakeImageProvider, FakeSpeechProvider, FakeVideoProvider


@pytest.fixture()
def fast_config(migrated_config: AppConfig) -> AppConfig:
    return replace(
        migrated_config,
        poll_initial_seconds=0.01,
        poll_max_seconds=0.02,
        lease_seconds=5,
    )


@pytest.fixture()
def services(fast_config: AppConfig, db: Database) -> Services:
    layout = WorkspaceLayout(fast_config.workspace_dir).ensure()
    return build_services(fast_config, layout, db)


def _outputs(db: Database, task_id: str) -> list[TaskOutput]:
    with db.session() as session:
        return list(session.scalars(select(TaskOutput).where(TaskOutput.task_id == task_id)))


def test_video_gen_task_succeeds(services: Services, tmp_path: Path) -> None:
    services.providers.register_video(FakeVideoProvider(tmp_path))
    scene = SceneInput(mode=VisualMode.T2V, prompt="biển hoàng hôn")
    task = services.queue.enqueue(
        TaskKind.VIDEO_GEN, {"scene": scene.model_dump(mode="json")}
    )
    services.worker.tick()
    done = services.queue.get(task.id)
    assert done.state == TaskState.SUCCEEDED.value
    outs = _outputs(services.db, task.id)
    assert len(outs) == 1 and outs[0].role == "video"
    assert done.effective_json["provider_id"] == "test.fake.video"
    assert done.effective_json["origin"] == "ai_generated"


def test_auto_i2v_requires_ready_image_profile(services: Services, tmp_path: Path) -> None:
    services.providers.register_video(FakeVideoProvider(tmp_path))
    assert VisualMode.AUTO_I2V not in services.providers.supported_modes()

    services.providers.register_image(FakeImageProvider(tmp_path))
    assert VisualMode.AUTO_I2V in services.providers.supported_modes()


def test_image_gen_task_succeeds(services: Services, tmp_path: Path) -> None:
    services.providers.register_image(FakeImageProvider(tmp_path))
    scene = SceneInput(mode=VisualMode.T2I, prompt="một bông hoa")
    task = services.queue.enqueue(
        TaskKind.IMAGE_GEN, {"scene": scene.model_dump(mode="json"), "prompt": "hoa"}
    )
    services.worker.tick()
    assert services.queue.get(task.id).state == TaskState.SUCCEEDED.value
    assert _outputs(services.db, task.id)[0].role == "image"


def test_tts_task_succeeds(services: Services, tmp_path: Path) -> None:
    services.providers.register_speech(FakeSpeechProvider())
    preset = services.voice.create_preset_profile("test.fake.speech", "giọng-nữ")
    scene = SceneInput(
        mode=VisualMode.T2V,
        prompt="x",
        narration_text="Xin chào Việt Nam",
        voice_profile_id=preset.id,
        audio_mode="preset",
    )
    task = services.queue.enqueue(
        TaskKind.TTS,
        {"scene": scene.model_dump(mode="json"), "text": scene.narration_text,
         "voice_profile_id": preset.id},
    )
    services.worker.tick()
    assert services.queue.get(task.id).state == TaskState.SUCCEEDED.value
    assert _outputs(services.db, task.id)[0].role == "audio"


def test_tts_without_engine_fails_typed(services: Services) -> None:
    scene = SceneInput(mode=VisualMode.T2V, prompt="x")
    task = services.queue.enqueue(TaskKind.TTS, {"scene": scene.model_dump(mode="json"), "text": "a"})
    services.worker.tick()
    done = services.queue.get(task.id)
    assert done.state == TaskState.FAILED.value
    assert done.error_code == "NO_SPEECH_ENGINE"


def test_ambiguous_submit_reconciles_without_duplicate(services: Services, tmp_path: Path) -> None:
    provider = FakeVideoProvider(tmp_path, fail_submit="unknown")
    services.providers.register_video(provider)
    scene = SceneInput(mode=VisualMode.T2V, prompt="x")
    task = services.queue.enqueue(TaskKind.VIDEO_GEN, {"scene": scene.model_dump(mode="json")})
    services.worker.tick()
    done = services.queue.get(task.id)
    assert done.state == TaskState.RECONCILE_REQUIRED.value
    assert provider.submitted == []


def test_full_prompt_only_pipeline(services: Services, tmp_path: Path) -> None:
    """VIDEO_GEN x2 -> COMPOSE -> QA with a fake engine and real FFmpeg."""
    services.providers.register_video(FakeVideoProvider(tmp_path))
    s1 = SceneInput(mode=VisualMode.T2V, prompt="cảnh một").model_dump(mode="json")
    s2 = SceneInput(mode=VisualMode.T2V, prompt="cảnh hai").model_dump(mode="json")
    created = services.queue.enqueue_plan(
        [
            {"key": "a", "kind": TaskKind.VIDEO_GEN, "request": {"scene": s1}, "deps": ()},
            {"key": "b", "kind": TaskKind.VIDEO_GEN, "request": {"scene": s2}, "deps": ()},
            {
                "key": "c",
                "kind": TaskKind.COMPOSE,
                "request": {
                    "scenes": [
                        {"ordinal": 0, "video_task": "$task:a"},
                        {"ordinal": 1, "video_task": "$task:b"},
                    ],
                    "export": {"width": 320, "height": 568, "fps": 30},
                },
                "deps": ("a", "b"),
            },
            {
                "key": "d",
                "kind": TaskKind.QA,
                "request": {"compose_task": "$task:c"},
                "deps": ("c",),
            },
        ]
    )
    for _ in range(6):
        services.worker.tick()
    assert services.queue.get(created["a"].id).state == TaskState.SUCCEEDED.value
    assert services.queue.get(created["c"].id).state == TaskState.SUCCEEDED.value
    qa = services.queue.get(created["d"].id)
    assert qa.state == TaskState.SUCCEEDED.value
    assert qa.effective_json["decodable"] is True
    assert qa.effective_json["width"] == 320
    assert qa.effective_json["height"] == 568
    compose_outs = _outputs(services.db, created["c"].id)
    assert any(o.role == "final" for o in compose_outs)
