from __future__ import annotations

from pathlib import Path

import pytest

from free_video_studio.application.services import Services
from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import TaskKind, TaskState, VisualMode
from free_video_studio.domain.scene import SceneInput
from tests.fixtures.fake_provider import FakeSpeechProvider
from tests.fixtures.media import make_tone


def test_clone_requires_attested_consent(services: Services, tmp_path: Path) -> None:
    audio = services.assets.import_file(make_tone(tmp_path / "sample.wav", duration=2))
    with pytest.raises(StudioError) as exc:
        services.voice.create_consent(
            scope="voice_clone", allowed_use="của tôi", attested_by_user=False
        )
    assert exc.value.code == ErrorCode.VOICE_CONSENT_REQUIRED
    consent = services.voice.create_consent(
        scope="voice_clone", allowed_use="video cá nhân của tôi", attested_by_user=True
    )
    profile = services.voice.create_clone_profile(
        engine_profile_id="test.fake.speech",
        reference_asset_id=audio.id,
        consent_id=consent.id,
    )
    assert profile.state == "pending_approval"
    with pytest.raises(StudioError) as exc:
        services.voice.assert_can_synthesize(profile.id)
    assert exc.value.code == ErrorCode.VOICE_CONSENT_REQUIRED
    services.voice.approve_profile(profile.id)
    services.voice.assert_can_synthesize(profile.id)  # approved -> no raise


def test_short_sample_rejected(services: Services, tmp_path: Path) -> None:
    short = services.assets.import_file(make_tone(tmp_path / "short.wav", duration=0.3))
    consent = services.voice.create_consent(
        scope="voice_clone", allowed_use="test", attested_by_user=True
    )
    with pytest.raises(StudioError) as exc:
        services.voice.create_clone_profile(
            engine_profile_id="x", reference_asset_id=short.id, consent_id=consent.id
        )
    assert exc.value.code == ErrorCode.VOICE_SAMPLE_INVALID


def test_revocation_cancels_pending_and_blocks(services: Services, tmp_path: Path) -> None:
    services.providers.register_speech(FakeSpeechProvider())
    audio = services.assets.import_file(make_tone(tmp_path / "sample.wav", duration=2))
    consent = services.voice.create_consent(
        scope="voice_clone", allowed_use="test", attested_by_user=True
    )
    profile = services.voice.create_clone_profile(
        engine_profile_id="test.fake.speech",
        reference_asset_id=audio.id,
        consent_id=consent.id,
    )
    services.voice.approve_profile(profile.id)
    scene = SceneInput(mode=VisualMode.T2V, prompt="x")
    task = services.queue.enqueue(
        TaskKind.TTS,
        {"scene": scene.model_dump(mode="json"), "text": "xin chào", "voice_profile_id": profile.id},
    )
    services.voice.revoke_consent(consent.id)
    assert services.queue.get(task.id).state == TaskState.CANCELLED.value
    with pytest.raises(StudioError) as exc:
        services.voice.assert_can_synthesize(profile.id)
    assert exc.value.code == ErrorCode.VOICE_CONSENT_REVOKED
