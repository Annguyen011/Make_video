from __future__ import annotations

from pathlib import Path

import pytest

from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import Pricing, VisualMode
from free_video_studio.infrastructure.providers.registry import ProviderRegistry
from tests.fixtures.fake_provider import FakeVideoProvider


def test_no_engine_typed_error(tmp_path: Path) -> None:
    registry = ProviderRegistry()
    with pytest.raises(StudioError) as exc:
        registry.video_for(mode=VisualMode.T2V)
    assert exc.value.code == ErrorCode.NO_VIDEO_ENGINE


def test_deterministic_selection_and_mode_filter(tmp_path: Path) -> None:
    registry = ProviderRegistry()
    registry.register_video(
        FakeVideoProvider(tmp_path, provider_id="test.z", modes=[VisualMode.T2V])
    )
    registry.register_video(
        FakeVideoProvider(tmp_path, provider_id="test.a", modes=[VisualMode.T2V])
    )
    registry.register_video(
        FakeVideoProvider(tmp_path, provider_id="test.m", modes=[VisualMode.I2V])
    )
    assert registry.video_for(mode=VisualMode.T2V).provider_id == "test.a"
    assert registry.video_for(mode=VisualMode.I2V).provider_id == "test.m"
    assert registry.supported_modes() == {VisualMode.T2V, VisualMode.I2V}


def test_paid_provider_never_selected(tmp_path: Path) -> None:
    registry = ProviderRegistry()
    registry.register_video(FakeVideoProvider(tmp_path, pricing=Pricing.PAID))
    with pytest.raises(StudioError) as exc:
        registry.video_for(mode=VisualMode.T2V)
    assert exc.value.code == ErrorCode.NO_VIDEO_ENGINE


def test_unknown_cap_provider_never_selected(tmp_path: Path) -> None:
    registry = ProviderRegistry()
    registry.register_video(FakeVideoProvider(tmp_path, pricing=Pricing.VERIFIED_FREE_CAP))
    with pytest.raises(StudioError):
        registry.video_for(mode=VisualMode.T2V)
