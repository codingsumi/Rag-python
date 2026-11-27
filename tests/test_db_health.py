"""Tests for GET /api/v1/health/db."""

from collections.abc import AsyncGenerator, Iterator
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import API_V1_PREFIX
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def test_db_health_success_against_running_postgres(client: TestClient) -> None:
    response = client.get(f"{API_V1_PREFIX}/health/db")

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "status": "healthy",
        "database": "PostgreSQL",
        "connection": "connected",
    }
    # Never leak connection details.
    body = response.text.lower()
    assert "password" not in body
    assert "asyncpg://" not in body
    assert "traceback" not in body


def test_db_health_failure_returns_503_without_internals() -> None:
    application = create_app()

    async def broken_db() -> AsyncGenerator[AsyncSession]:
        session = AsyncMock(spec=AsyncSession)
        session.execute = AsyncMock(side_effect=OSError("simulated db outage"))
        yield session

    application.dependency_overrides[get_db] = broken_db

    with TestClient(application) as client:
        response = client.get(f"{API_V1_PREFIX}/health/db")

    application.dependency_overrides.clear()

    assert response.status_code == 503
    payload = response.json()
    assert payload == {
        "status": "unhealthy",
        "database": "PostgreSQL",
        "connection": "failed",
    }
    body = response.text.lower()
    assert "simulated db outage" not in body
    assert "password" not in body
    assert "asyncpg://" not in body


def test_existing_liveness_health_unchanged(client: TestClient) -> None:
    response = client.get(f"{API_V1_PREFIX}/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
