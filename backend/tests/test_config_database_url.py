"""Tests for database URL construction in settings."""

from app.core.config import Settings


def test_default_postgres_port_avoids_system_5432() -> None:
    """Docker Compose publishes SumitRag DB on 5433; system Postgres keeps 5432."""
    settings = Settings()

    assert settings.postgres_port == 5433
    assert ":5433/" in settings.sqlalchemy_database_url
    assert settings.sqlalchemy_database_url.startswith("postgresql+asyncpg://")


def test_sqlalchemy_database_url_is_built_from_parts() -> None:
    settings = Settings(
        postgres_user="u",
        postgres_password="p",
        postgres_host="db",
        postgres_port=5433,
        postgres_db="rag",
        database_url="",
    )

    assert settings.sqlalchemy_database_url == "postgresql+asyncpg://u:p@db:5433/rag"


def test_database_url_override_wins() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://override:x@localhost:5433/override"
    )

    assert settings.sqlalchemy_database_url.startswith("postgresql+asyncpg://override:")
    assert ":5433/" in settings.sqlalchemy_database_url
