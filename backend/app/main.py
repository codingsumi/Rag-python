"""FastAPI application entrypoint (app factory pattern)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.routes.health import build_health_response
from app.core.config import Settings, get_settings
from app.core.constants import API_V1_PREFIX
from app.core.logging import (
    RequestLoggingMiddleware,
    app_logger,
    configure_logging,
)
from app.db.session import create_db_engine, create_session_factory
from app.schemas.health import HealthResponse, WelcomeResponse


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application.

    Using a factory (instead of a module-level only app) lets tests and
    different environments create fresh app instances with their own settings.
    """
    app_settings = settings or get_settings()
    configure_logging(app_settings)

    engine = create_db_engine(app_settings)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Attach DB resources on startup; dispose the engine on shutdown."""
        app.state.engine = engine
        app.state.session_factory = session_factory
        app_logger.info(
            "Database engine ready url_host=%s url_db=%s",
            app_settings.postgres_host,
            app_settings.postgres_db,
        )
        try:
            yield
        finally:
            await engine.dispose()
            app_logger.info("Database engine disposed")

    app = FastAPI(
        title=app_settings.app_name,
        description="Production-oriented RAG backend",
        version="0.1.0",
        debug=app_settings.debug,
        lifespan=lifespan,
    )
    # Keep references available even before lifespan runs (e.g. early imports).
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.settings = app_settings

    _configure_middleware(app, app_settings)
    _register_routes(app, app_settings)

    app_logger.info(
        "Application started name=%s env=%s log_level=%s",
        app_settings.app_name,
        app_settings.app_env,
        app_settings.log_level.upper(),
    )
    return app


def _configure_middleware(app: FastAPI, settings: Settings) -> None:
    """Attach middleware. Order matters: last added runs first on request."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestLoggingMiddleware)


def _register_routes(app: FastAPI, settings: Settings) -> None:
    """Wire versioned API routes and unversioned ops endpoints."""
    app.include_router(api_router, prefix=API_V1_PREFIX)

    @app.get(
        "/",
        response_model=WelcomeResponse,
        tags=["root"],
        include_in_schema=False,
    )
    async def index() -> WelcomeResponse:
        """Unversioned landing hint — real API lives under /api/v1."""
        return WelcomeResponse(
            message=(
                f"Welcome to {settings.app_name}. "
                f"Use {API_V1_PREFIX}/ for the versioned API."
            ),
            environment=settings.app_env,
        )

    @app.get("/health", response_model=HealthResponse, tags=["ops"])
    async def ops_health() -> HealthResponse:
        """Unversioned liveness probe for load balancers / Docker / K8s."""
        return build_health_response()


# Uvicorn entrypoint: `uv run uvicorn app.main:app --reload`
app = create_app()
