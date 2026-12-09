"""Runs the Agent Trio: plan, build, review, send back, and finalise.

The loop is bounded: at most `max_revisions` rounds of send-backs, then safe automatic repair.
Every model failure degrades to the offline planner for that deliverable, so a request always
ends with a valid plan.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.agents.devils_advocate import DevilsAdvocate
from app.agents.llm import LLMClient, LLMError
from app.agents.mastermind import Mastermind, default_task_plan, execution_waves
from app.agents.workhorse import Workhorse
from app.cache import TTLCache, plan_cache_key
from app.core.clock import today_ist
from app.fallback import fallback_section
from app.finalise import finalise_plan
from app.models.events import Actor, AgentEvent, EventKind
from app.models.plan import (
    Deliverable,
    Issue,
    PlanDraft,
    PlanResponse,
    Review,
    Section,
    TaskPlan,
)
from app.models.request import EventRequest

logger = logging.getLogger(__name__)

EventSink = Callable[[AgentEvent], Awaitable[None]]


async def discard_event(_: AgentEvent) -> None:
    """Default sink for callers that do not stream progress."""


@dataclass
class _Run:
    """State for one planning request."""

    request: EventRequest
    today: date
    emit: EventSink
    fallback_sections: set[Deliverable] = field(default_factory=set)

    async def say(
        self, kind: EventKind, agent: Actor, message: str, data: dict[str, Any] | None = None
    ) -> None:
        """Send one progress event to the client."""
        await self.emit(AgentEvent(kind=kind, agent=agent, message=message, data=data or {}))


class Orchestrator:
    """Coordinates Mastermind, Workhorse and Devil's Advocate."""

    def __init__(
        self,
        llm: LLMClient | None,
        *,
        max_revisions: int = 2,
        today: Callable[[], date] = today_ist,
        cache: TTLCache[PlanResponse] | None = None,
    ) -> None:
        self._mastermind = Mastermind(llm) if llm else None
        self._workhorse = Workhorse(llm) if llm else None
        self._advocate = DevilsAdvocate(llm)
        self._max_revisions = max_revisions
        self._today = today
        self._cache = cache

    async def run(self, request: EventRequest, emit: EventSink = discard_event) -> PlanResponse:
        """Produce a checked plan, streaming progress events to `emit`."""
        started = time.perf_counter()
        run = _Run(request=request, today=self._today(), emit=emit)
        key = plan_cache_key(request, run.today)
        response = self._cache.get(key) if self._cache else None
        if response is None:
            tasks = await self._plan(run)
            draft = await self._build(tasks, run)
            draft, reviews = await self._review_loop(draft, tasks, run)
            response = await self._finalise(draft, tasks, reviews, run, started)
            if self._cache is not None and response.mode == "ai":
                self._cache.set(key, response)
        await run.say("final", "system", "Your plan is ready.", response.model_dump(mode="json"))
        return response

    async def _plan(self, run: _Run) -> TaskPlan:
        await run.say("agent_start", "mastermind", "Mastermind is breaking the event into steps.")
        tasks: TaskPlan | None = None
        if self._mastermind is not None:
            try:
                tasks = await self._mastermind.plan(run.request, run.today)
            except LLMError:
                logger.warning("Mastermind unavailable; using the default task plan.")
        tasks = tasks or default_task_plan(run.request)
        message = f"Mastermind assigned {len(tasks.steps)} steps to Workhorse."
        await run.say("agent_output", "mastermind", message, tasks.model_dump(mode="json"))
        return tasks

    async def _build(self, tasks: TaskPlan, run: _Run) -> PlanDraft:
        """Run Workhorse wave by wave; deliverables in the same wave run in parallel."""
        sections: dict[Deliverable, Section] = {}
        for wave in execution_waves(tasks):
            context = dict(sections)
            results = await asyncio.gather(*(self._work(d, tasks, run, context) for d in wave))
            sections.update(zip(wave, results, strict=True))
        return PlanDraft.model_validate(sections)

    async def _work(
        self,
        deliverable: Deliverable,
        tasks: TaskPlan,
        run: _Run,
        context: dict[Deliverable, Section],
        issues: list[Issue] | None = None,
    ) -> Section:
        """Have Workhorse produce or revise one deliverable, falling back offline on failure."""
        previous = context.get(deliverable) if issues is not None else None
        verb = "revising" if previous else "working on"
        await run.say("agent_start", "workhorse", f"Workhorse is {verb} the {deliverable}.")
        section: Section | None = None
        if self._workhorse is not None:
            try:
                section = await self._workhorse.execute(
                    deliverable,
                    steps=tasks.steps_for(deliverable),
                    request=run.request,
                    today=run.today,
                    context=context,
                    previous=previous,
                    issues=issues,
                )
            except LLMError:
                logger.warning("Workhorse unavailable for %s; using offline planner.", deliverable)
        if section is None:
            section = fallback_section(deliverable, run.request, run.today, context)
            run.fallback_sections.add(deliverable)
        data: dict[str, Any] = {deliverable: section.model_dump(mode="json")}
        await run.say("agent_output", "workhorse", f"Workhorse finished the {deliverable}.", data)
        return section

    async def _review_loop(
        self, draft: PlanDraft, tasks: TaskPlan, run: _Run
    ) -> tuple[PlanDraft, list[Review]]:
        """Review, and send failing deliverables back until approved or out of rounds."""
        reviews: list[Review] = []
        for round_no in range(1, self._max_revisions + 2):
            await run.say(
                "agent_start", "devils_advocate", f"Devil's Advocate is checking round {round_no}."
            )
            review = await self._advocate.review(draft, run.request, run.today, round_no)
            reviews.append(review)
            blocking = sum(issue.is_blocking for issue in review.issues)
            outcome = "approved the plan" if not blocking else f"found {blocking} problem(s)"
            message = f"Round {round_no}: Devil's Advocate {outcome}."
            await run.say("review", "devils_advocate", message, review.model_dump(mode="json"))
            failing = review.failing_sections()
            if review.verdict == "approved" or round_no > self._max_revisions or not failing:
                break
            draft = await self._send_back(draft, tasks, review, failing, run)
        return draft, reviews

    async def _send_back(
        self,
        draft: PlanDraft,
        tasks: TaskPlan,
        review: Review,
        failing: list[Deliverable],
        run: _Run,
    ) -> PlanDraft:
        """Return only the failing deliverables to Workhorse, each with its own issues."""
        message = f"Devil's Advocate sent the {', '.join(failing)} back to Workhorse."
        await run.say("revision", "devils_advocate", message, {"sections": list(failing)})
        context: dict[Deliverable, Section] = {
            "schedule": draft.schedule,
            "budget": draft.budget,
            "checklist": draft.checklist,
        }
        revised = await asyncio.gather(
            *(
                self._work(d, tasks, run, context, [i for i in review.issues if i.section == d])
                for d in failing
            )
        )
        return draft.model_copy(update=dict(zip(failing, revised, strict=True)))

    async def _finalise(
        self, draft: PlanDraft, tasks: TaskPlan, reviews: list[Review], run: _Run, started: float
    ) -> PlanResponse:
        response = finalise_plan(
            draft,
            tasks=tasks,
            reviews=reviews,
            request=run.request,
            today=run.today,
            fallback_sections=run.fallback_sections,
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
        if response.repairs:
            message = f"Applied {len(response.repairs)} automatic fix(es) after the final review."
            await run.say("revision", "system", message, {"repairs": response.repairs})
        return response
