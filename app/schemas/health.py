"""Response schemas for root and health endpoints."""

from pydantic import BaseModel, Field


class WelcomeResponse(BaseModel):
    """Payload returned by GET /."""

    message: str = Field(description="Human-readable welcome message")
    environment: str = Field(description="Current application environment")


class HealthResponse(BaseModel):
    """Payload returned by GET /health."""

    status: str = Field(description="Liveness status, e.g. healthy")
    app: str = Field(description="Application name")
    environment: str = Field(description="Current application environment")


class DatabaseHealthResponse(BaseModel):
    """Payload returned by GET /api/v1/health/db."""

    status: str = Field(description="Overall DB health: healthy or unhealthy")
    database: str = Field(description="Database product name")
    connection: str = Field(description="Connection state: connected or failed")
