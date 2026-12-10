from __future__ import annotations

import sqlite3

from free_video_studio.config import AppConfig
from free_video_studio.infrastructure.db.migrations import upgrade_database
from free_video_studio.infrastructure.db.repositories import get_setting, set_setting
from free_video_studio.infrastructure.db.session import Database


def test_migration_creates_v3_tables(config: AppConfig) -> None:
    upgrade_database(config)
    con = sqlite3.connect(config.db_path)
    tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    con.close()
    for required in (
        "projects",
        "scenes",
        "scene_assets",
        "tasks",
        "task_deps",
        "task_attempts",
        "task_outputs",
        "handoffs",
        "voice_profiles",
        "voice_consents",
        "asset_rights",
        "export_records",
        "assets",
        "provider_profiles",
        "batches",
        "assemblies",
        "assembly_items",
        "audio_rights",
        "presets",
        "app_settings",
    ):
        assert required in tables, required


def test_foreign_keys_and_wal(db: Database) -> None:
    with db.session() as session:
        conn = session.connection()
        fk = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
        journal = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
    assert fk == 1
    assert str(journal).lower() == "wal"


def test_settings_roundtrip(db: Database) -> None:
    with db.session() as session:
        assert get_setting(session, "theme", "dark") == "dark"
        set_setting(session, "theme", "light")
    with db.session() as session:
        assert get_setting(session, "theme") == "light"
