"""Response model for the health check endpoint."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness status returned by `GET /api/health`."""

    status: Literal["ok"] = "ok"
    version: str
