"""API routes for TrioPlan."""

from fastapi import APIRouter

from app import __version__
from app.models.health import HealthResponse

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    """Liveness probe used by Cloud Run and the deployed smoke test."""
    return HealthResponse(version=__version__)
