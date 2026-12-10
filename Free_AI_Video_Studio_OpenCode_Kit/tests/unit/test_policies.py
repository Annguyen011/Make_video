from __future__ import annotations

import pytest

from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import DataLocation, Pricing
from free_video_studio.domain.policies import (
    ensure_free_policy,
    ensure_transfer_allowed,
    is_automatically_usable,
)


def test_local_compute_allowed() -> None:
    ensure_free_policy(Pricing.LOCAL_NO_API_FEE)


def test_paid_blocked() -> None:
    with pytest.raises(StudioError) as exc:
        ensure_free_policy(Pricing.PAID)
    assert exc.value.code == ErrorCode.PAID_BLOCKED


def test_unknown_pricing_blocked() -> None:
    with pytest.raises(StudioError) as exc:
        ensure_free_policy(Pricing.UNKNOWN)
    assert exc.value.code == ErrorCode.FREE_CAP_UNKNOWN


def test_verified_free_cap_requires_proof() -> None:
    with pytest.raises(StudioError) as exc:
        ensure_free_policy(Pricing.VERIFIED_FREE_CAP)
    assert exc.value.code == ErrorCode.FREE_CAP_UNKNOWN
    ensure_free_policy(Pricing.VERIFIED_FREE_CAP, free_cap_verified=True)


def test_automatic_usability() -> None:
    assert is_automatically_usable(Pricing.LOCAL_NO_API_FEE, False)
    assert not is_automatically_usable(Pricing.VERIFIED_FREE_CAP, False)
    assert is_automatically_usable(Pricing.VERIFIED_FREE_CAP, True)
    assert not is_automatically_usable(Pricing.UNKNOWN, False)


def test_remote_transfer_needs_consent() -> None:
    ensure_transfer_allowed(DataLocation.LOCAL, False)
    with pytest.raises(StudioError) as exc:
        ensure_transfer_allowed(DataLocation.THIRD_PARTY, False)
    assert exc.value.code == ErrorCode.CLOUD_UPLOAD_NOT_APPROVED
    ensure_transfer_allowed(DataLocation.THIRD_PARTY, True)
