"""HTTP tests for authentication routes."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.constants import API_V1_PREFIX
from app.core.security import create_access_token
from app.db.session import create_db_engine, create_session_factory
from app.main import create_app
from app.models.user import User


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def _unique_email(prefix: str = "route") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:12]}@example.com"


def _assert_no_password_leak(payload: dict) -> None:
    assert "hashed_password" not in payload
    assert "password" not in payload


async def _set_user_active(user_id: uuid.UUID, *, is_active: bool) -> None:
    engine = create_db_engine()
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            user = await session.get(User, user_id)
            assert user is not None
            user.is_active = is_active
            await session.commit()
    finally:
        await engine.dispose()


async def _delete_user(user_id: uuid.UUID) -> None:
    engine = create_db_engine()
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            user = await session.get(User, user_id)
            assert user is not None
            await session.delete(user)
            await session.commit()
    finally:
        await engine.dispose()


# --- Register ----------------------------------------------------------------


def test_register_success(client: TestClient) -> None:
    email = _unique_email("reg")
    response = client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": email, "password": "password12"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["email"] == email.lower()
    assert payload["is_active"] is True
    assert "id" in payload
    assert "created_at" in payload
    _assert_no_password_leak(payload)


def test_register_duplicate_email(client: TestClient) -> None:
    email = _unique_email("dup")
    body = {"email": email, "password": "password12"}
    assert client.post(f"{API_V1_PREFIX}/auth/register", json=body).status_code == 201

    response = client.post(f"{API_V1_PREFIX}/auth/register", json=body)
    assert response.status_code == 409
    assert "already registered" in response.json()["detail"].lower()


def test_register_invalid_email(client: TestClient) -> None:
    response = client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": "not-an-email", "password": "password12"},
    )
    assert response.status_code == 422


def test_register_short_password(client: TestClient) -> None:
    response = client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": _unique_email("short"), "password": "short"},
    )
    assert response.status_code == 422


# --- Login -------------------------------------------------------------------


def test_login_success(client: TestClient) -> None:
    email = _unique_email("login")
    password = "password12"
    client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": email, "password": password},
    )

    response = client.post(
        f"{API_V1_PREFIX}/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["access_token"]
    _assert_no_password_leak(payload)


def test_login_wrong_password(client: TestClient) -> None:
    email = _unique_email("badpw")
    client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": email, "password": "password12"},
    )
    response = client.post(
        f"{API_V1_PREFIX}/auth/login",
        json={"email": email, "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_login_nonexistent_user(client: TestClient) -> None:
    response = client.post(
        f"{API_V1_PREFIX}/auth/login",
        json={"email": _unique_email("missing"), "password": "password12"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_login_inactive_user(client: TestClient) -> None:
    email = _unique_email("inactive")
    password = "password12"
    register = client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": email, "password": password},
    )
    user_id = uuid.UUID(register.json()["id"])
    asyncio.run(_set_user_active(user_id, is_active=False))

    response = client.post(
        f"{API_V1_PREFIX}/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 403
    assert "inactive" in response.json()["detail"].lower()


# --- /me ---------------------------------------------------------------------


def test_me_with_valid_token(client: TestClient) -> None:
    email = _unique_email("me")
    password = "password12"
    register = client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": email, "password": password},
    )
    token = client.post(
        f"{API_V1_PREFIX}/auth/login",
        json={"email": email, "password": password},
    ).json()["access_token"]

    response = client.get(
        f"{API_V1_PREFIX}/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["id"] == register.json()["id"]
    assert payload["email"] == email.lower()
    _assert_no_password_leak(payload)


def test_me_missing_authorization_header(client: TestClient) -> None:
    response = client.get(f"{API_V1_PREFIX}/auth/me")
    assert response.status_code == 401


def test_me_invalid_token(client: TestClient) -> None:
    response = client.get(
        f"{API_V1_PREFIX}/auth/me",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert response.status_code == 401


def test_me_expired_token(client: TestClient) -> None:
    email = _unique_email("expired")
    register = client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": email, "password": "password12"},
    )
    token = create_access_token(
        register.json()["id"],
        expires_delta=timedelta(seconds=-1),
    )

    response = client.get(
        f"{API_V1_PREFIX}/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401


def test_me_deleted_user(client: TestClient) -> None:
    email = _unique_email("deleted")
    register = client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": email, "password": "password12"},
    )
    user_id = uuid.UUID(register.json()["id"])
    token = client.post(
        f"{API_V1_PREFIX}/auth/login",
        json={"email": email, "password": "password12"},
    ).json()["access_token"]

    asyncio.run(_delete_user(user_id))

    response = client.get(
        f"{API_V1_PREFIX}/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401


def test_me_inactive_user(client: TestClient) -> None:
    email = _unique_email("meinact")
    register = client.post(
        f"{API_V1_PREFIX}/auth/register",
        json={"email": email, "password": "password12"},
    )
    user_id = uuid.UUID(register.json()["id"])
    token = client.post(
        f"{API_V1_PREFIX}/auth/login",
        json={"email": email, "password": "password12"},
    ).json()["access_token"]

    asyncio.run(_set_user_active(user_id, is_active=False))

    response = client.get(
        f"{API_V1_PREFIX}/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_health_endpoints_still_work(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/health").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/health/db").status_code == 200
