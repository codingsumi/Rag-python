"""Root / welcome route."""

from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.health import WelcomeResponse

router = APIRouter(tags=["root"])


@router.get("/", response_model=WelcomeResponse)
async def root() -> WelcomeResponse:
    """Welcome endpoint — confirms the API is reachable."""
    settings = get_settings()
    return WelcomeResponse(
        message=f"Welcome to {settings.app_name}",
        environment=settings.app_env,
    )
