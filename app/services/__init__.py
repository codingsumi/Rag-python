"""Application service layer (business logic)."""

from app.services.auth import (
    AuthError,
    EmailAlreadyRegisteredError,
    InactiveUserError,
    InvalidCredentialsError,
    authenticate_user,
    normalize_email,
    register_user,
)

__all__ = [
    "AuthError",
    "EmailAlreadyRegisteredError",
    "InactiveUserError",
    "InvalidCredentialsError",
    "authenticate_user",
    "normalize_email",
    "register_user",
]
