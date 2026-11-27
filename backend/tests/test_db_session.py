"""Tests for SQLAlchemy async engine, session factory, and get_db."""

from collections.abc import AsyncGenerator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.db.session import create_db_engine, create_session_factory, get_db
from app.main import create_app


@pytest.fixture
def db_settings() -> Settings:
    return Settings(
        app_name="DbFoundationTest",
        app_env="test",
        debug=False,
        log_level="WARNING",
        postgres_user="sumitrag",
        postgres_password="sumitrag",
        postgres_host="localhost",
        postgres_port=5433,
        postgres_db="sumitrag",
        database_url="",
    )


def test_base_is_declarative() -> None:
    assert hasattr(Base, "metadata")
    assert Base.__name__ == "Base"


def test_create_db_engine_uses_settings_url(db_settings: Settings) -> None:
    engine = create_db_engine(db_settings)

    assert isinstance(engine, AsyncEngine)
    assert str(engine.url).startswith("postgresql+asyncpg://")
    assert engine.url.host == "localhost"
    assert engine.url.port == 5433
    assert engine.url.database == "sumitrag"
    # Password must not appear in repr/logs accidentally via our assertions path;
    # engine URL still carries it — ensure we did not hardcode a different secret.
    assert engine.url.username == db_settings.postgres_user


@pytest.mark.asyncio
async def test_create_session_factory_binds_engine(db_settings: Settings) -> None:
    engine = create_db_engine(db_settings)
    session_factory = create_session_factory(engine)

    assert isinstance(session_factory, async_sessionmaker)
    async with session_factory() as session:
        assert isinstance(session, AsyncSession)
        assert session.bind is engine
    await engine.dispose()


@pytest.mark.asyncio
async def test_get_db_yields_async_session(db_settings: Settings) -> None:
    engine = create_db_engine(db_settings)
    session_factory = create_session_factory(engine)

    request = MagicMock()
    request.app.state.session_factory = session_factory

    agen: AsyncGenerator[AsyncSession] = get_db(request)
    session = await agen.__anext__()

    assert isinstance(session, AsyncSession)
    await agen.aclose()
    await engine.dispose()


def test_app_lifespan_attaches_and_disposes_engine(db_settings: Settings) -> None:
    application = create_app(settings=db_settings)

    with TestClient(application) as client:
        assert isinstance(client.app.state.engine, AsyncEngine)
        assert isinstance(client.app.state.session_factory, async_sessionmaker)
        response = client.get("/health")
        assert response.status_code == 200

    # Lifespan shutdown completed without error (engine disposed).
