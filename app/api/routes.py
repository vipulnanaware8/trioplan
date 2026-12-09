"""API routes for TrioPlan. Routes stay thin: they validate, delegate and respond."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app import __version__
from app.api.dependencies import (
    enforce_rate_limit,
    get_app_settings,
    get_orchestrator,
    require_json,
)
from app.api.planning import plan_with_deadline, stream_plan_events
from app.config import Settings
from app.models.health import HealthResponse
from app.models.plan import PlanResponse
from app.models.request import EventRequest
from app.orchestrator import Orchestrator, discard_event

router = APIRouter(prefix="/api")

PLAN_GUARDS = [Depends(require_json), Depends(enforce_rate_limit)]
OrchestratorDep = Annotated[Orchestrator, Depends(get_orchestrator)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]


@router.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    """Liveness probe used by Cloud Run and the deployed smoke test."""
    return HealthResponse(version=__version__)


@router.post("/plan", response_model=PlanResponse, dependencies=PLAN_GUARDS, tags=["planning"])
async def create_plan(
    payload: EventRequest, orchestrator: OrchestratorDep, settings: SettingsDep
) -> PlanResponse:
    """Plan an event and return the checked plan with its full review history."""
    return await plan_with_deadline(
        orchestrator, payload, discard_event, settings.request_timeout_seconds
    )


@router.post("/plan/stream", dependencies=PLAN_GUARDS, tags=["planning"])
async def stream_plan(
    payload: EventRequest, orchestrator: OrchestratorDep, settings: SettingsDep
) -> StreamingResponse:
    """Plan an event, streaming each agent's progress as Server-Sent Events."""
    events = stream_plan_events(orchestrator, payload, settings.request_timeout_seconds)
    return StreamingResponse(
        events, media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )
