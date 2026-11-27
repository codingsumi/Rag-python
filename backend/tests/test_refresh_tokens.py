"""Tests for opaque refresh tokens, rotation, reuse detection, and logout."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.constants import API_V1_PREFIX
from app.core.security import decode_access_token
from app.db.session import create_db_engine, create_session_factory
from app.main import create_app
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.services.token import (
    RefreshTokenError,
    RefreshTokenReuseError,
    create_refresh_token,
    generate_refresh_token,
    hash_refresh_token,
    rotate_refresh_token,
)

TRUSTED_ORIGIN = "http://localhost:3000"
AUTH = f"{API_V1_PREFIX}/auth"


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def _unique_email(prefix: str = "refresh") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:12]}@example.com"


def _register_and_login(client: TestClient) -> tuple[str, str, dict]:
    email = _unique_email()
    password = "password12"
    client.post(f"{AUTH}/register", json={"email": email, "password": password})
    response = client.post(f"{AUTH}/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return email, password, response.json()


def _set_refresh_cookie(client: TestClient, value: str) -> None:
    """Replace refresh_token in the httpx2 jar (domain-scoped; avoids duplicates)."""
    path = get_settings().refresh_cookie_path
    for cookie in list(client.cookies.jar):
        if cookie.name == "refresh_token":
            client.cookies.delete(cookie.name, domain=cookie.domain, path=cookie.path)
    client.cookies.set(
        "refresh_token",
        value,
        domain="testserver.local",
        path=path,
    )


# --- Generation / hashing ----------------------------------------------------


def test_generate_refresh_token_is_random_and_long() -> None:
    a = generate_refresh_token()
    b = generate_refresh_token()
    assert a != b
    # token_urlsafe(32) → ~43 chars; ensure high entropy material.
    assert len(a) >= 40


def test_hash_refresh_token_is_sha256_hex_and_stable() -> None:
    raw = "sample-refresh-token-value"
    digest = hash_refresh_token(raw)
    assert digest == hash_refresh_token(raw)
    assert len(digest) == 64
    assert digest != raw


@pytest.mark.asyncio
async def test_create_refresh_token_persists_hash_only() -> None:
    engine = create_db_engine()
    factory = create_session_factory(engine)
    email = _unique_email("persist")
    try:
        async with factory() as session:
            user = User(
                email=email,
                hashed_password="not-used-in-this-test",
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)

            raw = await create_refresh_token(session, user=user)
            rows = (
                (
                    await session.execute(
                        select(RefreshToken).where(RefreshToken.user_id == user.id)
                    )
                )
                .scalars()
                .all()
            )

        assert len(rows) == 1
        assert rows[0].token_hash == hash_refresh_token(raw)
        assert rows[0].token_hash != raw
        assert raw not in rows[0].token_hash
    finally:
        async with factory() as session:
            user = (
                await session.execute(select(User).where(User.email == email))
            ).scalar_one_or_none()
            if user is not None:
                await session.delete(user)
                await session.commit()
        await engine.dispose()


# --- Login cookie ------------------------------------------------------------


def test_login_sets_httponly_refresh_cookie_not_in_json(client: TestClient) -> None:
    settings = get_settings()
    _, _, body = _register_and_login(client)

    assert "access_token" in body
    assert "refresh_token" not in body
    assert settings.refresh_cookie_name in client.cookies

    # Inspect Set-Cookie attributes from a fresh login response.
    email = _unique_email("cookie")
    client.post(f"{AUTH}/register", json={"email": email, "password": "password12"})
    response = client.post(
        f"{AUTH}/login",
        json={"email": email, "password": "password12"},
    )
    set_cookie = response.headers.get("set-cookie", "")
    lowered = set_cookie.lower()
    assert settings.refresh_cookie_name in set_cookie
    assert "httponly" in lowered
    assert f"path={settings.refresh_cookie_path}" in lowered
    assert "samesite=lax" in lowered
    if settings.refresh_cookie_secure:
        assert "secure" in lowered
    else:
        # Development default: Secure attribute not set.
        assert "; secure" not in lowered and not lowered.strip().endswith("secure")


# --- Refresh / rotation ------------------------------------------------------


def test_refresh_rotates_token_and_issues_access(client: TestClient) -> None:
    _register_and_login(client)
    old_refresh = client.cookies.get("refresh_token")
    assert old_refresh

    response = client.post(
        f"{AUTH}/refresh",
        headers={"Origin": TRUSTED_ORIGIN},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["access_token"]
    assert "refresh_token" not in payload
    decode_access_token(payload["access_token"])

    new_refresh = client.cookies.get("refresh_token")
    assert new_refresh
    assert new_refresh != old_refresh


def test_old_refresh_token_invalid_after_rotation(client: TestClient) -> None:
    _register_and_login(client)
    old_refresh = client.cookies.get("refresh_token")
    assert old_refresh

    assert (
        client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN}).status_code
        == 200
    )

    # Force the rotated (old) value back into the cookie jar.
    _set_refresh_cookie(client, old_refresh)
    reuse = client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN})
    assert reuse.status_code == 401


def test_refresh_rejects_unknown_token(client: TestClient) -> None:
    _set_refresh_cookie(client, generate_refresh_token())
    response = client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN})
    assert response.status_code == 401


def test_refresh_rejects_expired_token(client: TestClient) -> None:
    email = _unique_email("expired")
    password = "password12"
    client.post(f"{AUTH}/register", json={"email": email, "password": password})
    login = client.post(f"{AUTH}/login", json={"email": email, "password": password})
    assert login.status_code == 200
    raw = client.cookies.get("refresh_token")
    assert raw

    engine = create_db_engine()
    factory = create_session_factory(engine)

    async def _expire() -> None:
        async with factory() as session:
            row = (
                await session.execute(
                    select(RefreshToken).where(
                        RefreshToken.token_hash == hash_refresh_token(raw)
                    )
                )
            ).scalar_one()
            row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
            await session.commit()

    asyncio.run(_expire())
    asyncio.run(engine.dispose())

    response = client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN})
    assert response.status_code == 401


def test_refresh_rejects_inactive_user(client: TestClient) -> None:
    email = _unique_email("inact")
    password = "password12"
    reg = client.post(f"{AUTH}/register", json={"email": email, "password": password})
    user_id = uuid.UUID(reg.json()["id"])
    assert (
        client.post(
            f"{AUTH}/login", json={"email": email, "password": password}
        ).status_code
        == 200
    )

    engine = create_db_engine()
    factory = create_session_factory(engine)

    async def _deactivate() -> None:
        async with factory() as session:
            user = await session.get(User, user_id)
            assert user is not None
            user.is_active = False
            await session.commit()

    asyncio.run(_deactivate())
    asyncio.run(engine.dispose())

    response = client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN})
    assert response.status_code == 401


def test_refresh_reuse_revokes_family(client: TestClient) -> None:
    _register_and_login(client)
    first = client.cookies.get("refresh_token")
    assert first

    assert (
        client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN}).status_code
        == 200
    )
    second = client.cookies.get("refresh_token")
    assert second and second != first

    # Reuse first (already rotated) → family revoked.
    _set_refresh_cookie(client, first)
    assert (
        client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN}).status_code
        == 401
    )

    # Second token (same family) should now also be dead.
    _set_refresh_cookie(client, second)
    assert (
        client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN}).status_code
        == 401
    )


@pytest.mark.asyncio
async def test_concurrent_refresh_second_attempt_fails() -> None:
    """Serialized FOR UPDATE: winner rotates; loser hits reuse/invalid path."""
    engine = create_db_engine()
    factory = create_session_factory(engine)
    email = _unique_email("conc")
    try:
        async with factory() as session:
            user = User(email=email, hashed_password="x")
            session.add(user)
            await session.commit()
            await session.refresh(user)
            raw = await create_refresh_token(session, user=user)

        async with factory() as s1, factory() as s2:
            # First rotation succeeds.
            rotated = await rotate_refresh_token(s1, raw_token=raw)
            assert rotated.refresh_token != raw
            # Second use of the same raw token must fail (reuse detection).
            with pytest.raises((RefreshTokenReuseError, RefreshTokenError)):
                await rotate_refresh_token(s2, raw_token=raw)
    finally:
        async with factory() as session:
            user = (
                await session.execute(select(User).where(User.email == email))
            ).scalar_one_or_none()
            if user is not None:
                await session.delete(user)
                await session.commit()
        await engine.dispose()


def test_refresh_requires_trusted_origin(client: TestClient) -> None:
    _register_and_login(client)
    response = client.post(f"{AUTH}/refresh")
    assert response.status_code == 403


# --- Logout ------------------------------------------------------------------


def test_logout_revokes_and_clears_cookie(client: TestClient) -> None:
    _register_and_login(client)
    raw = client.cookies.get("refresh_token")
    assert raw

    response = client.post(f"{AUTH}/logout", headers={"Origin": TRUSTED_ORIGIN})
    assert response.status_code == 204
    # Cookie cleared from jar / Set-Cookie max-age.
    assert client.cookies.get("refresh_token") in (None, "")

    _set_refresh_cookie(client, raw)
    assert (
        client.post(f"{AUTH}/refresh", headers={"Origin": TRUSTED_ORIGIN}).status_code
        == 401
    )


def test_logout_is_idempotent(client: TestClient) -> None:
    _register_and_login(client)
    headers = {"Origin": TRUSTED_ORIGIN}
    assert client.post(f"{AUTH}/logout", headers=headers).status_code == 204
    assert client.post(f"{AUTH}/logout", headers=headers).status_code == 204


def test_access_token_still_works_after_logout(client: TestClient) -> None:
    """Logout revokes refresh only — access JWT remains valid until expiry."""
    _, _, body = _register_and_login(client)
    access = body["access_token"]
    assert (
        client.post(f"{AUTH}/logout", headers={"Origin": TRUSTED_ORIGIN}).status_code
        == 204
    )
    me = client.get(
        f"{AUTH}/me",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert me.status_code == 200
