from __future__ import annotations

import uuid

import pytest

from free_video_studio.application.dag import (
    plan_project,
    plan_single_clip,
    resolve_placeholders,
    topological_order,
)
from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import AssetRole, AudioMode, VisualMode
from free_video_studio.domain.project import ProjectInput
from free_video_studio.domain.scene import SceneInput


def test_topological_order():
    order = topological_order({"a": [], "b": ["a"], "c": ["a"], "d": ["b", "c"]})
    assert order.index("a") < order.index("b") < order.index("d")
    assert order.index("a") < order.index("c") < order.index("d")


def test_topological_order_cycle():
    with pytest.raises(StudioError) as exc:
        topological_order({"a": ["c"], "b": ["a"], "c": ["b"]})
    assert exc.value.code == ErrorCode.CYCLE_DETECTED


def test_topological_order_self_cycle():
    with pytest.raises(StudioError):
        topological_order({"a": ["a"]})


def test_topological_order_missing_dep():
    with pytest.raises(StudioError) as exc:
        topological_order({"a": ["zzz"]})
    assert exc.value.code == ErrorCode.NOT_FOUND


def test_plan_project_prompt_only_has_no_image_task():
    project = ProjectInput(
        title="p",
        scenes=[SceneInput(mode=VisualMode.T2V, prompt="biển lúc hoàng hôn")],
    )
    entries = plan_project(
        project,
        supported_modes={VisualMode.T2V},
        speech_available=False,
    )
    kinds = [e.kind.value for e in entries]
    assert "IMAGE_GEN" not in kinds
    assert "VIDEO_GEN" in kinds
    assert "COMPOSE" in kinds
    assert "QA" in kinds
    assert "EXPORT" in kinds
    edges = {e.key: list(e.deps) for e in entries}
    topological_order(edges)  # acyclic


def test_plan_project_auto_i2v_orders_image_before_video():
    character_id, background_id = str(uuid.uuid4()), str(uuid.uuid4())
    project = ProjectInput(
        title="p",
        scenes=[
            SceneInput(
                mode=VisualMode.AUTO_I2V,
                prompt="làng quê lúc bình minh",
                image_profile="test.image.profile",
                asset_roles={
                    AssetRole.SUBJECT_IMAGE: [character_id],
                    AssetRole.REFERENCE_IMAGE: [background_id],
                },
            )
        ],
    )
    entries = plan_project(
        project, supported_modes={VisualMode.AUTO_I2V}, speech_available=False
    )
    by_key = {e.key: e for e in entries}
    assert by_key["s0:image"].kind.value == "IMAGE_GEN"
    assert by_key["s0:image"].request["prompt"] == "làng quê lúc bình minh"
    assert by_key["s0:image"].request["scene"]["image_profile"] == "test.image.profile"
    assert "s0:image" in by_key["s0:video"].deps
    assert by_key["s0:video"].request["scene"]["asset_roles"] == {
        "subject_image": [character_id],
        "reference_image": [background_id],
    }


def test_plan_unsupported_mode_raises():
    project = ProjectInput(title="p", scenes=[SceneInput(mode=VisualMode.V2V, prompt="x", asset_roles={"source_video": [str(uuid.uuid4())]})])
    with pytest.raises(StudioError) as exc:
        plan_project(project, supported_modes=set(), speech_available=False)
    assert exc.value.code == ErrorCode.UNSUPPORTED_MODE


def test_plan_audio_without_speech_engine_raises():
    scene = SceneInput(
        mode=VisualMode.T2V,
        prompt="x",
        audio_mode=AudioMode.PRESET,
        narration_text="Xin chào",
        voice_profile_id=str(uuid.uuid4()),
    )
    with pytest.raises(StudioError) as exc:
        plan_single_clip(scene, supported_modes={VisualMode.T2V}, speech_available=False)
    assert exc.value.code == ErrorCode.NO_SPEECH_ENGINE


def test_resolve_placeholders():
    data = {"a": "$task:k1", "b": ["$task:k2", "plain"], "c": {"d": "$task:k1"}}
    out = resolve_placeholders(data, {"k1": "id1", "k2": "id2"})
    assert out == {"a": "id1", "b": ["id2", "plain"], "c": {"d": "id1"}}
    with pytest.raises(StudioError):
        resolve_placeholders("$task:missing", {})
