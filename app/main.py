"""Application factory and ASGI entry point (`uvicorn app.main:app`)."""

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from app import __version__
from app.agents.llm import build_llm_client
from app.api.errors import register_error_handlers
from app.api.routes import router
from app.cache import TTLCache
from app.config import Settings, get_settings
from app.core.rate_limit import RateLimiter
from app.core.security import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.models.plan import PlanResponse
from app.orchestrator import Orchestrator

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def configure_logging() -> None:
    """Plain structured-enough logs on stdout, which Cloud Run collects. Inputs are never logged."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )


def create_app(
    settings: Settings | None = None, orchestrator: Orchestrator | None = None
) -> FastAPI:
    """Build the FastAPI app.

    `orchestrator` can be injected (tests use a scripted model). Interactive API docs are
    disabled in production to reduce the exposed surface.
    """
    settings = settings or get_settings()
    configure_logging()
    show_docs = not settings.is_production
    app = FastAPI(
        title="TrioPlan",
        version=__version__,
        docs_url="/docs" if show_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if show_docs else None,
    )
    app.state.settings = settings
    app.state.orchestrator = orchestrator or Orchestrator(
        build_llm_client(settings),
        max_revisions=settings.max_revisions,
        cache=TTLCache[PlanResponse](),
    )
    app.state.rate_limiter = RateLimiter(capacity=settings.rate_limit_per_minute)
    register_error_handlers(app)
    app.include_router(router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        """The single-page web app."""
        return FileResponse(STATIC_DIR / "index.html")

    # Added last = runs first: headers wrap everything, including 413 responses.
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(SecurityHeadersMiddleware)
    return app


app = create_app()
