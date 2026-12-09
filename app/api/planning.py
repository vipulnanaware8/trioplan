"""Running a plan for the API: an overall deadline and Server-Sent Events streaming."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from app.api.errors import GENERIC_ERROR
from app.models.events import AgentEvent
from app.models.plan import PlanResponse
from app.models.request import EventRequest
from app.orchestrator import EventSink, Orchestrator

logger = logging.getLogger(__name__)


async def plan_with_deadline(
    orchestrator: Orchestrator, request: EventRequest, emit: EventSink, timeout_seconds: float
) -> PlanResponse:
    """Run the agents, but never make the user wait longer than the deadline.

    If the deadline passes, the offline planner produces the plan instead.
    """
    try:
        async with asyncio.timeout(timeout_seconds):
            return await orchestrator.run(request, emit)
    except TimeoutError:
        logger.warning("Planning exceeded %.0f s; using the offline planner.", timeout_seconds)
        await emit(
            AgentEvent(
                kind="revision",
                agent="system",
                message="The AI agents took too long, so the offline planner made this plan.",
            )
        )
        return await Orchestrator(None).run(request, emit)


def format_sse(event: AgentEvent) -> str:
    """Encode one event in Server-Sent Events format (JSON has no raw newlines)."""
    return f"event: {event.kind}\ndata: {event.model_dump_json()}\n\n"


async def stream_plan_events(
    orchestrator: Orchestrator, request: EventRequest, timeout_seconds: float
) -> AsyncIterator[str]:
    """Yield progress events as they happen, ending with "final" or "error"."""
    queue: asyncio.Queue[AgentEvent | None] = asyncio.Queue()

    async def produce() -> None:
        try:
            await plan_with_deadline(orchestrator, request, queue.put, timeout_seconds)
        except Exception:
            logger.exception("Streaming plan failed")
            await queue.put(AgentEvent(kind="error", agent="system", message=GENERIC_ERROR))
        finally:
            await queue.put(None)

    task = asyncio.create_task(produce())
    try:
        while (event := await queue.get()) is not None:
            yield format_sse(event)
    finally:
        # Stops the agents if the client disconnects early; a no-op once finished.
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
