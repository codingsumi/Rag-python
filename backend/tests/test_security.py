"""Tests for password hashing and JWT helpers."""

import uuid
from datetime import timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


@pytest.fixture
def auth_settings() -> Settings:
    return Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-not-for-production-use",
        jwt_algorithm="HS256",
        access_token_expire_minutes=30,
    )


def test_hash_password_is_not_plaintext() -> None:
    hashed = hash_password("S3cure-Pass!")
    assert hashed != "S3cure-Pass!"
    assert hashed.startswith("$2")


def test_verify_password_accepts_correct_secret() -> None:
    hashed = hash_password("correct-horse")
    assert verify_password("correct-horse", hashed) is True
    assert verify_password("wrong-horse", hashed) is False


def test_verify_password_rejects_garbage_hash() -> None:
    assert verify_password("anything", "not-a-bcrypt-hash") is False


def test_create_and_decode_access_token(auth_settings: Settings) -> None:
    user_id = uuid.uuid4()
    token = create_access_token(user_id, settings=auth_settings)

    payload = decode_access_token(token, settings=auth_settings)
    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"
    assert "exp" in payload
    assert "iat" in payload


def test_decode_rejects_tampered_token(auth_settings: Settings) -> None:
    token = create_access_token(uuid.uuid4(), settings=auth_settings)
    tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")

    with pytest.raises(jwt.PyJWTError):
        decode_access_token(tampered, settings=auth_settings)


def test_decode_rejects_expired_token(auth_settings: Settings) -> None:
    token = create_access_token(
        uuid.uuid4(),
        settings=auth_settings,
        expires_delta=timedelta(seconds=-1),
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token, settings=auth_settings)


def test_token_does_not_embed_password(auth_settings: Settings) -> None:
    token = create_access_token(uuid.uuid4(), settings=auth_settings)
    payload = decode_access_token(token, settings=auth_settings)
    assert "password" not in payload
    assert "hashed_password" not in payload
