"""Smoke tests for Alembic configuration wiring."""

from pathlib import Path

from alembic.config import Config

from app.core.config import get_settings
from app.db.base import Base

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_alembic_ini_and_versions_dir_exist() -> None:
    assert (BACKEND_ROOT / "alembic.ini").is_file()
    assert (BACKEND_ROOT / "alembic" / "env.py").is_file()
    assert (BACKEND_ROOT / "alembic" / "versions").is_dir()


def test_alembic_config_loads_script_location() -> None:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    assert cfg.get_main_option("script_location").endswith("alembic")


def test_alembic_uses_application_settings_url() -> None:
    settings = get_settings()
    assert settings.sqlalchemy_database_url.startswith("postgresql+asyncpg://")
    assert str(settings.postgres_port) in settings.sqlalchemy_database_url


def test_target_metadata_is_shared_base() -> None:
    # env.py sets target_metadata = Base.metadata; ensure Base is ready.
    assert Base.metadata is not None
    assert {
        "users",
        "knowledge_bases",
        "documents",
        "document_chunks",
        "chat_sessions",
        "chat_messages",
    } <= set(Base.metadata.tables)
