"""Application logging configuration and request access logs."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.core.config import Settings

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

access_logger = logging.getLogger("app.access")
app_logger = logging.getLogger("app")


def configure_logging(settings: Settings) -> None:
    """Configure root logging from settings.

    `force=True` lets reload/tests re-apply config cleanly.
    """
    level = _resolve_level(settings.log_level)

    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        datefmt=LOG_DATE_FORMAT,
        force=True,
    )

    # Our middleware already logs requests; quiet uvicorn's duplicate access line.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

    # Keep framework noise down unless we are debugging.
    if level > logging.DEBUG:
        logging.getLogger("uvicorn.error").setLevel(logging.INFO)


def _resolve_level(level_name: str) -> int:
    """Convert LOG_LEVEL string to a logging level constant."""
    level = getattr(logging, level_name.upper(), None)
    if not isinstance(level, int):
        return logging.INFO
    return level


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log method, path, status code, and duration for each request."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Response],
    ) -> Response:
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - started) * 1000

        access_logger.info(
            "%s %s -> %s (%.1fms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response
