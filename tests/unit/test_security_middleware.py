"""Edge cases of the security middleware, tested at the ASGI level."""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.security import BodySizeLimitMiddleware, SecurityHeadersMiddleware


async def ok_app(scope: Scope, receive: Receive, send: Send) -> None:
    await receive()
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


async def run(app: ASGIApp, scope: Scope) -> list[Message]:
    sent: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": b"{}", "more_body": False}

    async def send(message: Message) -> None:
        sent.append(message)

    await app(scope, receive, send)
    return sent


def http_scope(headers: list[tuple[bytes, bytes]], path: str = "/api/plan") -> Scope:
    return {"type": "http", "path": path, "headers": headers}


async def test_non_numeric_content_length_is_rejected() -> None:
    sent = await run(BodySizeLimitMiddleware(ok_app, 100), http_scope([(b"content-length", b"x")]))

    assert sent[0]["status"] == 413
    assert json.loads(sent[1]["body"]) == {"detail": "Request body is too large."}


async def test_small_body_passes_through() -> None:
    sent = await run(BodySizeLimitMiddleware(ok_app, 100), http_scope([(b"content-length", b"2")]))

    assert sent[0]["status"] == 200


async def test_non_http_scopes_are_untouched() -> None:
    calls: list[str] = []

    async def lifespan_app(scope: Scope, receive: Receive, send: Send) -> None:
        calls.append(scope["type"])

    for middleware in (
        BodySizeLimitMiddleware(lifespan_app, 100),
        SecurityHeadersMiddleware(lifespan_app),
    ):
        await run(middleware, {"type": "lifespan"})

    assert calls == ["lifespan", "lifespan"]


async def test_existing_headers_are_not_duplicated() -> None:
    async def app_with_csp(scope: Scope, receive: Receive, send: Send) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-security-policy", b"custom")],
            }
        )
        await send({"type": "http.response.body", "body": b""})

    sent = await run(SecurityHeadersMiddleware(app_with_csp), http_scope([], path="/"))

    csp = [value for key, value in sent[0]["headers"] if key == b"content-security-policy"]
    assert csp == [b"custom"]
    assert (b"cache-control", b"no-store") not in sent[0]["headers"]  # only /api is no-store
