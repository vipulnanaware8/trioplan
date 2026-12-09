"""Application factory and ASGI entry point (`uvicorn app.main:app`)."""

from fastapi import FastAPI

from app import __version__
from app.api.routes import router
from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI app.

    Interactive API docs are disabled in production to reduce the exposed surface.
    """
    settings = settings or get_settings()
    show_docs = not settings.is_production
    app = FastAPI(
        title="TrioPlan",
        version=__version__,
        docs_url="/docs" if show_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if show_docs else None,
    )
    app.include_router(router)
    return app


app = create_app()
