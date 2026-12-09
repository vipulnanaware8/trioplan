"""Error handlers that give clear messages without exposing internals or echoing input."""

import logging
from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

GENERIC_ERROR = "Something went wrong. Please try again."


def _field(location: Sequence[Any]) -> str:
    """Turn a validation error location such as ("body", "budget") into "budget"."""
    names = [str(part) for part in location[1:] if isinstance(part, str)]
    return ".".join(names) or "general"


def _message(error: dict[str, Any]) -> str:
    """Pydantic messages without the internal "Value error, " prefix."""
    return str(error.get("msg", "Invalid value.")).removeprefix("Value error, ")


async def validation_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """422 with one plain-language message per field. Submitted values are not echoed back."""
    errors = exc.errors() if isinstance(exc, RequestValidationError) else []
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": "Some details are invalid.",
            "errors": [{"field": _field(e["loc"]), "message": _message(e)} for e in errors],
        },
    )


async def unexpected_error_handler(request: Request, _: Exception) -> JSONResponse:
    """500 with a generic message; the details go only to the server log."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content={"detail": GENERIC_ERROR}
    )


def register_error_handlers(app: FastAPI) -> None:
    """Install the handlers on an app."""
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
