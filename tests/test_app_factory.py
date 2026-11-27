"""Tests for the create_app() factory."""

from fastapi import FastAPI

from app.core.config import Settings
from app.main import create_app


def test_create_app_returns_fastapi_instance() -> None:
    app = create_app()
    assert isinstance(app, FastAPI)
    assert app.title


def test_create_app_accepts_custom_settings() -> None:
    settings = Settings(app_name="FactoryTestApp", app_env="test", debug=True)
    app = create_app(settings=settings)

    assert app.title == "FactoryTestApp"
    assert app.debug is True
