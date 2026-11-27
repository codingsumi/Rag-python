"""CSRF / Origin checks for cookie-authenticated auth endpoints."""

from __future__ import annotations

from fastapi import HTTPException, Request, status

from app.core.config import Settings, get_settings


def require_trusted_origin(
    request: Request,
    settings: Settings | None = None,
) -> None:
    """Reject cross-site cookie posts when Origin is missing or untrusted.

    Browsers send `Origin` on cross-origin and most same-site XHR/fetch calls.
    Combined with SameSite cookies + CORS credentials, this blocks classic CSRF.
    Frontend must call with `credentials: 'include'` from an allowed origin.
    """
    app_settings = settings or get_settings()
    if not app_settings.csrf_protect_cookie_auth:
        return

    origin = request.headers.get("origin")
    if origin is None:
        # Non-browser clients / curl: allow when CSRF flag is on only if we
        # also accept a matching Referer host — keep strict for browsers.
        referer = request.headers.get("referer")
        if referer is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing Origin header",
            )
        trusted = app_settings.cors_origins_list
        if not any(
            referer.startswith(f"{allowed}/") or referer == allowed
            for allowed in trusted
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Origin not allowed",
            )
        return

    if origin not in app_settings.cors_origins_list:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origin not allowed",
        )
