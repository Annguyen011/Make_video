"""Small repository helpers shared by services and UI."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AppSetting, Asset, ProviderProfile


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_setting(session: Session, key: str, default: Any = None) -> Any:
    row = session.get(AppSetting, key)
    return default if row is None else row.value_json


def set_setting(session: Session, key: str, value: Any) -> None:
    row = session.get(AppSetting, key)
    if row is None:
        session.add(AppSetting(key=key, value_json=value, updated_at=utcnow()))
    else:
        row.value_json = value
        row.updated_at = utcnow()


def get_asset(session: Session, asset_id: str) -> Asset | None:
    return session.get(Asset, asset_id)


def list_profiles(session: Session) -> list[ProviderProfile]:
    return list(session.scalars(select(ProviderProfile).order_by(ProviderProfile.id)))
