"""Authentication HTTP routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.csrf import require_trusted_origin
from app.core.config import Settings, get_settings
from app.core.cookies import clear_refresh_token_cookie, set_refresh_token_cookie
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse
from app.services.auth import (
    EmailAlreadyRegisteredError,
    InactiveUserError,
    InvalidCredentialsError,
    authenticate_user,
    get_user_by_email,
    register_user,
)
from app.services.token import (
    RefreshTokenError,
    RefreshTokenReuseError,
    create_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: UserRegister,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Register a new user account."""
    try:
        return await register_user(
            db,
            email=str(payload.email),
            password=payload.password,
        )
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=exc.message,
        ) from None


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: UserLogin,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Authenticate, return access JWT, and set HttpOnly refresh cookie.

    Access tokens stay in JSON. Refresh tokens are cookie-only (never in body).
    Existing access JWTs remain valid until expiry after logout — there is no
    access-token blacklist.
    """
    try:
        token_response = await authenticate_user(
            db,
            email=str(payload.email),
            password=payload.password,
            settings=settings,
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=exc.message,
        ) from None

    user = await get_user_by_email(db, str(payload.email))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    raw_refresh = await create_refresh_token(db, user=user, settings=settings)
    set_refresh_token_cookie(response, raw_refresh, settings)
    return token_response


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Rotate refresh cookie and issue a new access token."""
    require_trusted_origin(request, settings)

    raw_token = request.cookies.get(settings.refresh_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    try:
        rotated = await rotate_refresh_token(
            db,
            raw_token=raw_token,
            settings=settings,
        )
    except RefreshTokenReuseError:
        clear_refresh_token_cookie(response, settings)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        ) from None
    except RefreshTokenError as exc:
        clear_refresh_token_cookie(response, settings)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
        ) from None

    set_refresh_token_cookie(response, rotated.refresh_token, settings)
    return TokenResponse(access_token=rotated.access_token, token_type="bearer")


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Revoke refresh token (if present) and clear the cookie. Idempotent."""
    require_trusted_origin(request, settings)

    raw_token = request.cookies.get(settings.refresh_cookie_name)
    if raw_token:
        await revoke_refresh_token(db, raw_token=raw_token)

    clear_refresh_token_cookie(response, settings)


@router.get("/me", response_model=UserResponse)
async def read_current_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Return the authenticated user's public profile."""
    return current_user
