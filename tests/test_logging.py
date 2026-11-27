"""Tests for logging configuration and access logs."""

import logging
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import configure_logging
from app.main import create_app


def test_configure_logging_accepts_valid_level() -> None:
    settings = Settings(log_level="DEBUG", app_env="test")
    configure_logging(settings)

    assert logging.getLogger().level == logging.DEBUG


def test_configure_logging_falls_back_on_invalid_level() -> None:
    settings = Settings(log_level="NOT_A_LEVEL", app_env="test")
    configure_logging(settings)

    assert logging.getLogger().level == logging.INFO


def test_request_access_log_is_emitted() -> None:
    settings = Settings(app_name="LogTest", app_env="test", log_level="INFO")

    with patch("app.core.logging.access_logger.info") as mock_info:
        client = TestClient(create_app(settings=settings))
        response = client.get("/health")

    assert response.status_code == 200
    assert mock_info.called
    assert any("/health" in str(call.args) for call in mock_info.call_args_list)
