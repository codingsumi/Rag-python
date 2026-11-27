"""HttpOnly refresh-token cookie helpers."""

from __future__ import annotations

from typing import Literal

from fastapi import Response

from app.core.config import Settings

SameSite = Literal["lax", "strict", "none"]


def _normalize_samesite(value: str) -> SameSite:
    normalized = value.lower().strip()
    if normalized not in {"lax", "strict", "none"}:
        return "lax"
    return normalized  # type: ignore[return-value]


def set_refresh_token_cookie(
    response: Response,
    raw_token: str,
    settings: Settings,
) -> None:
    """Attach opaque refresh token as HttpOnly cookie (never log the value)."""
    samesite = _normalize_samesite(settings.refresh_cookie_samesite)
    secure = settings.refresh_cookie_secure
    if samesite == "none":
        secure = True

    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path=settings.refresh_cookie_path,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
    )


def clear_refresh_token_cookie(response: Response, settings: Settings) -> None:
    """Clear refresh cookie using the same path/attributes as when set."""
    samesite = _normalize_samesite(settings.refresh_cookie_samesite)
    secure = settings.refresh_cookie_secure
    if samesite == "none":
        secure = True

    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=settings.refresh_cookie_path,
        secure=secure,
        httponly=True,
        samesite=samesite,
    )
