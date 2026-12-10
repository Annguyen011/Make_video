"""Migration runner used by the application at startup."""

from __future__ import annotations


from alembic import command
from alembic.config import Config

from ...config import AppConfig
from ..resources import resource_root


def _config(config: AppConfig) -> Config:
    root = resource_root()
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{config.db_path}")
    return cfg


def upgrade_database(config: AppConfig) -> None:
    config.workspace_dir.mkdir(parents=True, exist_ok=True)
    command.upgrade(_config(config), "head")


def migration_head(config: AppConfig) -> str | None:
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(_config(config)).get_current_head()
