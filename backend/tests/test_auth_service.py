"""Tests for auth schemas and authentication service (no HTTP routes)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import decode_access_token, verify_password
from app.db.session import create_db_engine, create_session_factory
from app.models.user import User
from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse
from app.services.auth import (
    EmailAlreadyRegisteredError,
    InactiveUserError,
    InvalidCredentialsError,
    authenticate_user,
    normalize_email,
    register_user,
)


@pytest.fixture
def auth_settings() -> Settings:
    return Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-phase-3-2-not-for-prod",
        jwt_algorithm="HS256",
        access_token_expire_minutes=30,
    )


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_db_engine()
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        yield session
    await engine.dispose()


def _unique_email(prefix: str = "user") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:12]}@example.com"


# --- Schema validation -----------------------------------------------------


def test_user_register_accepts_valid_payload() -> None:
    payload = UserRegister(email="Person@Example.COM", password="password1")
    # EmailStr normalizes the domain part to lowercase.
    assert str(payload.email).lower() == "person@example.com"
    assert payload.password == "password1"


def test_user_register_rejects_invalid_email() -> None:
    with pytest.raises(ValidationError):
        UserRegister(email="not-an-email", password="password1")


def test_user_register_rejects_short_password() -> None:
    with pytest.raises(ValidationError):
        UserRegister(email="ok@example.com", password="short")


def test_user_login_schema_requires_email_and_password() -> None:
    payload = UserLogin(email="ok@example.com", password="x")
    assert payload.email == "ok@example.com"


def test_user_response_excludes_hashed_password() -> None:
    fields = UserResponse.model_fields
    assert "hashed_password" not in fields
    assert "password" not in fields
    assert {"id", "email", "is_active", "created_at"} <= set(fields)


def test_normalize_email_strips_and_lowercases() -> None:
    assert normalize_email("  Sam@Example.COM ") == "sam@example.com"


# --- Registration ----------------------------------------------------------


@pytest.mark.asyncio
async def test_register_user_success(db_session: AsyncSession) -> None:
    email = _unique_email("reg")
    password = "secure-pass-1"

    user = await register_user(db_session, email=email, password=password)

    assert isinstance(user, User)
    assert user.email == email.lower()
    assert user.is_active is True
    assert user.hashed_password != password
    assert verify_password(password, user.hashed_password) is True
    assert UserResponse.model_validate(user).email == user.email


@pytest.mark.asyncio
async def test_register_user_duplicate_email(db_session: AsyncSession) -> None:
    email = _unique_email("dup")
    await register_user(db_session, email=email, password="secure-pass-1")

    with pytest.raises(EmailAlreadyRegisteredError, match="already registered"):
        await register_user(db_session, email=email.upper(), password="secure-pass-2")


@pytest.mark.asyncio
async def test_register_stores_password_as_hash(db_session: AsyncSession) -> None:
    email = _unique_email("hash")
    password = "another-secure"
    user = await register_user(db_session, email=email, password=password)

    assert password not in user.hashed_password
    assert user.hashed_password.startswith("$2")


# --- Login / authenticate --------------------------------------------------


@pytest.mark.asyncio
async def test_authenticate_user_success(
    db_session: AsyncSession,
    auth_settings: Settings,
) -> None:
    email = _unique_email("login")
    password = "login-pass-99"
    user = await register_user(db_session, email=email, password=password)

    token = await authenticate_user(
        db_session,
        email=email,
        password=password,
        settings=auth_settings,
    )

    assert isinstance(token, TokenResponse)
    assert token.token_type == "bearer"
    assert token.access_token
    payload = decode_access_token(token.access_token, settings=auth_settings)
    assert payload["sub"] == str(user.id)


@pytest.mark.asyncio
async def test_authenticate_incorrect_password(
    db_session: AsyncSession,
    auth_settings: Settings,
) -> None:
    email = _unique_email("badpw")
    await register_user(db_session, email=email, password="correct-pass")

    with pytest.raises(InvalidCredentialsError, match="Invalid email or password"):
        await authenticate_user(
            db_session,
            email=email,
            password="wrong-pass",
            settings=auth_settings,
        )


@pytest.mark.asyncio
async def test_authenticate_nonexistent_user(
    db_session: AsyncSession,
    auth_settings: Settings,
) -> None:
    with pytest.raises(InvalidCredentialsError, match="Invalid email or password"):
        await authenticate_user(
            db_session,
            email=_unique_email("missing"),
            password="whatever-1",
            settings=auth_settings,
        )


@pytest.mark.asyncio
async def test_authenticate_inactive_user(
    db_session: AsyncSession,
    auth_settings: Settings,
) -> None:
    email = _unique_email("inactive")
    password = "inactive-pass"
    user = await register_user(db_session, email=email, password=password)
    user.is_active = False
    await db_session.commit()

    with pytest.raises(InactiveUserError, match="inactive"):
        await authenticate_user(
            db_session,
            email=email,
            password=password,
            settings=auth_settings,
        )
