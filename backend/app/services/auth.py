"""Authentication business logic (no HTTP routes)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import TokenResponse


class AuthError(Exception):
    """Base authentication error with a client-safe message."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class EmailAlreadyRegisteredError(AuthError):
    """Raised when registration email is already taken."""


class InvalidCredentialsError(AuthError):
    """Raised for wrong password or unknown email (same safe message)."""


class InactiveUserError(AuthError):
    """Raised when credentials are valid but the account is disabled."""


def normalize_email(email: str) -> str:
    """Strip and lowercase email for consistent storage/lookup."""
    return email.strip().lower()


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    """Fetch a user by normalized email, or None."""
    normalized = normalize_email(email)
    result = await session.execute(select(User).where(User.email == normalized))
    return result.scalar_one_or_none()


async def register_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
) -> User:
    """Create a new user with a bcrypt-hashed password."""
    normalized = normalize_email(email)

    existing = await get_user_by_email(session, normalized)
    if existing is not None:
        raise EmailAlreadyRegisteredError("Email already registered")

    user = User(
        email=normalized,
        hashed_password=hash_password(password),
        is_active=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def authenticate_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    settings: Settings | None = None,
) -> TokenResponse:
    """Validate credentials and return a JWT access token.

    Unknown email and wrong password share the same error message so callers
    cannot probe which emails exist.
    """
    app_settings = settings or get_settings()
    user = await get_user_by_email(session, email)

    if user is None or not verify_password(password, user.hashed_password):
        raise InvalidCredentialsError("Invalid email or password")

    if not user.is_active:
        raise InactiveUserError("User account is inactive")

    access_token = create_access_token(user.id, settings=app_settings)
    return TokenResponse(access_token=access_token, token_type="bearer")
