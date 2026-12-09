"""FastAPI dependencies: app services from state, JSON-only requests and rate limiting."""

from fastapi import HTTPException, Request, status

from app.config import Settings
from app.core.rate_limit import RateLimiter, client_key
from app.orchestrator import Orchestrator


def get_app_settings(request: Request) -> Settings:
    """Settings the app was created with."""
    settings: Settings = request.app.state.settings
    return settings


def get_orchestrator(request: Request) -> Orchestrator:
    """The shared orchestrator (holds the model client and cache)."""
    orchestrator: Orchestrator = request.app.state.orchestrator
    return orchestrator


async def require_json(request: Request) -> None:
    """Reject request bodies that are not declared as JSON."""
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Send the request as JSON (Content-Type: application/json).",
        )


async def enforce_rate_limit(request: Request) -> None:
    """Limit how many plans one client can request per minute."""
    limiter: RateLimiter = request.app.state.rate_limiter
    settings = get_app_settings(request)
    if not limiter.allow(client_key(request, settings.trusted_proxy_hops)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many plans requested. Please wait a minute and try again.",
            headers={"Retry-After": str(limiter.retry_after_seconds())},
        )
