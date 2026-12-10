from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from free_video_studio.domain.models import AssetRole, AudioMode, VisualMode
from free_video_studio.domain.project import ExportConfig, ProjectInput
from free_video_studio.domain.scene import SceneInput
from free_video_studio.domain.voice import SpeechRequest

UID = str(uuid.uuid4())


def test_vietnamese_multiline_prompt_preserved() -> None:
    prompt = "Một ngôi làng Việt Nam lúc bình minh.\nMáy quay chậm rãi.\n\"Trích dẫn\" & ký tự đặc biệt."
    scene = SceneInput(mode=VisualMode.T2V, prompt=prompt)
    restored = SceneInput.model_validate_json(scene.model_dump_json())
    assert restored.prompt == prompt


def test_empty_prompt_rejected() -> None:
    with pytest.raises(ValidationError):
        SceneInput(mode=VisualMode.T2V, prompt="")


def test_prompt_whitespace_rejected() -> None:
    with pytest.raises(ValidationError):
        SceneInput(mode=VisualMode.T2V, prompt="   ")


def test_prompt_max_8000() -> None:
    with pytest.raises(ValidationError):
        SceneInput(mode=VisualMode.T2V, prompt="x" * 8001)
    assert SceneInput(mode=VisualMode.T2V, prompt="x" * 8000).prompt


def test_i2v_requires_start_image() -> None:
    with pytest.raises(ValidationError):
        SceneInput(mode=VisualMode.I2V, prompt="move")
    ok = SceneInput(
        mode=VisualMode.I2V,
        prompt="move",
        asset_roles={AssetRole.START_IMAGE: [UID]},
    )
    assert ok.asset_roles[AssetRole.START_IMAGE] == [UID]


def test_t2v_does_not_require_image() -> None:
    scene = SceneInput(mode=VisualMode.T2V, prompt="just a prompt")
    assert scene.asset_roles == {}


def test_t2v_accepts_separate_optional_character_and_background_images() -> None:
    character_id, background_id = str(uuid.uuid4()), str(uuid.uuid4())
    scene = SceneInput(
        mode=VisualMode.T2V,
        prompt="Một nhân vật đi trong rừng",
        asset_roles={
            AssetRole.SUBJECT_IMAGE: [character_id],
            AssetRole.REFERENCE_IMAGE: [background_id],
        },
    )
    assert scene.asset_roles == {
        AssetRole.SUBJECT_IMAGE: [character_id],
        AssetRole.REFERENCE_IMAGE: [background_id],
    }


def test_auto_i2v_does_not_require_reference_images() -> None:
    scene = SceneInput(mode=VisualMode.AUTO_I2V, prompt="Một chiếc thuyền trên hồ")
    assert scene.asset_roles == {}


def test_incompatible_role_rejected() -> None:
    with pytest.raises(ValidationError):
        SceneInput(
            mode=VisualMode.T2V,
            prompt="x",
            asset_roles={AssetRole.START_IMAGE: [UID]},
        )


def test_motion_requires_both_roles() -> None:
    with pytest.raises(ValidationError):
        SceneInput(
            mode=VisualMode.MOTION_TRANSFER,
            prompt="walk",
            asset_roles={AssetRole.SUBJECT_IMAGE: [UID]},
        )


def test_clone_audio_requires_profile() -> None:
    with pytest.raises(ValidationError):
        SceneInput(
            mode=VisualMode.T2V,
            prompt="x",
            audio_mode=AudioMode.CLONE,
            narration_text="Xin chào",
        )


def test_extra_fields_forbidden() -> None:
    with pytest.raises(ValidationError):
        SceneInput(mode=VisualMode.T2V, prompt="x", unknown_field=1)  # type: ignore[call-arg]


def test_project_unique_scene_ids() -> None:
    scene = SceneInput(mode=VisualMode.T2V, prompt="a")
    with pytest.raises(ValidationError):
        ProjectInput(title="p", scenes=[scene, scene])


def test_export_odd_dimensions_rejected() -> None:
    with pytest.raises(ValidationError):
        ExportConfig(width=1081, height=1920)


def test_speech_request_exactly_one_voice() -> None:
    with pytest.raises(ValidationError):
        SpeechRequest(text="xin chào", engine_profile="vieneu")
    with pytest.raises(ValidationError):
        SpeechRequest(
            text="xin chào", engine_profile="vieneu", preset_id="a", voice_profile_id=UID
        )
    ok = SpeechRequest(text="xin chào", engine_profile="vieneu", preset_id="giọng-nữ")
    assert ok.locale == "vi-VN"
