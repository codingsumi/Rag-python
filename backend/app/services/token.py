"""Opaque refresh-token lifecycle: create, rotate, revoke, reuse detection."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.models.refresh_token import RefreshToken
from app.models.user import User


class RefreshTokenError(Exception):
    """Base refresh-token failure with a client-safe message."""

    def __init__(self, message: str = "Invalid refresh token") -> None:
        self.message = message
        super().__init__(message)


class RefreshTokenReuseError(RefreshTokenError):
    """Presented token was already rotated — possible theft."""

    def __init__(self) -> None:
        super().__init__("Invalid refresh token")


@dataclass(frozen=True, slots=True)
class RotatedTokens:
    """Result of a successful refresh rotation."""

    access_token: str
    refresh_token: str
    user: User


def generate_refresh_token() -> str:
    """Generate an opaque refresh token (>= 256 bits of randomness)."""
    return secrets.token_urlsafe(32)  # 256 bits


def hash_refresh_token(raw_token: str) -> str:
    """SHA-256 hex digest of the raw refresh token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


async def create_refresh_token(
    session: AsyncSession,
    *,
    user: User,
    settings: Settings | None = None,
    family_id: uuid.UUID | None = None,
) -> str:
    """Persist a new refresh-token hash and return the raw token once."""
    app_settings = settings or get_settings()
    raw_token = generate_refresh_token()
    record = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_token),
        family_id=family_id or uuid.uuid4(),
        expires_at=datetime.now(UTC)
        + timedelta(days=app_settings.refresh_token_expire_days),
    )
    session.add(record)
    await session.commit()
    await session.refresh(record)
    return raw_token


async def revoke_refresh_token(
    session: AsyncSession,
    *,
    raw_token: str,
) -> bool:
    """Revoke a single refresh token by raw value. Returns True if found."""
    token_hash = hash_refresh_token(raw_token)
    result = await session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    record = result.scalar_one_or_none()
    if record is None:
        return False
    if record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        await session.commit()
    return True


async def revoke_token_family(
    session: AsyncSession,
    *,
    family_id: uuid.UUID,
) -> int:
    """Revoke all still-active tokens in a rotation family. Returns count."""
    now = datetime.now(UTC)
    result = await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    return int(result.rowcount or 0)


async def rotate_refresh_token(
    session: AsyncSession,
    *,
    raw_token: str,
    settings: Settings | None = None,
) -> RotatedTokens:
    """Validate + rotate a refresh token; issue a new access token.

    Uses `SELECT … FOR UPDATE` so concurrent refresh attempts serialize.
    Presenting an already-rotated token revokes the entire family.
    """
    app_settings = settings or get_settings()
    token_hash = hash_refresh_token(raw_token)

    result = await session.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .options(selectinload(RefreshToken.user))
        .with_for_update()
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise RefreshTokenError

    if record.revoked_at is not None:
        await revoke_token_family(session, family_id=record.family_id)
        await session.commit()
        raise RefreshTokenReuseError

    if record.expires_at <= datetime.now(UTC):
        record.revoked_at = datetime.now(UTC)
        await session.commit()
        raise RefreshTokenError

    user = record.user
    if user is None or not user.is_active:
        record.revoked_at = datetime.now(UTC)
        await session.commit()
        raise RefreshTokenError("User account is inactive")

    new_raw = generate_refresh_token()
    replacement = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(new_raw),
        family_id=record.family_id,
        expires_at=datetime.now(UTC)
        + timedelta(days=app_settings.refresh_token_expire_days),
    )
    session.add(replacement)
    await session.flush()

    record.revoked_at = datetime.now(UTC)
    record.replaced_by_token_id = replacement.id
    await session.commit()
    await session.refresh(user)

    access_token = create_access_token(user.id, settings=app_settings)
    return RotatedTokens(
        access_token=access_token,
        refresh_token=new_raw,
        user=user,
    )
