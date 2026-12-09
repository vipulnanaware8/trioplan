"""Workhorse: completes Mastermind's steps and revises work the Devil's Advocate sends back."""

from datetime import date

from app.agents.llm import LLMClient
from app.agents.prompts import WORKHORSE_SYSTEM, workhorse_prompt
from app.models.plan import SECTION_MODELS, Deliverable, Issue, Section, TaskStep
from app.models.request import EventRequest


class Workhorse:
    """The execution agent. One model call per deliverable covers all of its steps."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def execute(
        self,
        deliverable: Deliverable,
        *,
        steps: list[TaskStep],
        request: EventRequest,
        today: date,
        context: dict[Deliverable, Section],
        previous: Section | None = None,
        issues: list[Issue] | None = None,
    ) -> Section:
        """Produce a deliverable, or revise `previous` to fix `issues`."""
        prompt = workhorse_prompt(deliverable, steps, request, today, context, previous, issues)
        return await self._llm.generate(
            agent="workhorse",
            system=WORKHORSE_SYSTEM,
            prompt=prompt,
            schema=SECTION_MODELS[deliverable],
            temperature=0.5 if previous is None else 0.2,
        )
