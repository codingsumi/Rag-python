"""Health / liveness routes."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import app_logger
from app.db.session import get_db
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(tags=["health"])


def build_health_response() -> HealthResponse:
    """Shared health payload for versioned API and ops probes."""
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        app=settings.app_name,
        environment=settings.app_env,
    )


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness check under the versioned API (/api/v1/health)."""
    return build_health_response()


@router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": DatabaseHealthResponse,
            "description": "Database unreachable",
        }
    },
)
async def database_health(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> DatabaseHealthResponse:
    """Readiness-style check: runs `SELECT 1` through the app DB session."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        # Log full error server-side; never return credentials or exception text.
        app_logger.exception("Database health check failed")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return DatabaseHealthResponse(
            status="unhealthy",
            database="PostgreSQL",
            connection="failed",
        )

    return DatabaseHealthResponse(
        status="healthy",
        database="PostgreSQL",
        connection="connected",
    )
