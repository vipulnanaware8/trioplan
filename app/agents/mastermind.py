"""Mastermind: breaks the event into steps and assigns them to Workhorse."""

from datetime import date

from app.agents.llm import LLMClient
from app.agents.prompts import MASTERMIND_SYSTEM, mastermind_prompt
from app.models.plan import DELIVERABLES, Deliverable, TaskPlan, TaskStep
from app.models.request import EventRequest

MAX_STEPS = 8


class Mastermind:
    """The planning agent."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def plan(self, request: EventRequest, today: date) -> TaskPlan:
        """Ask the model for a task plan, then make sure it is complete and consistent."""
        plan = await self._llm.generate(
            agent="mastermind",
            system=MASTERMIND_SYSTEM,
            prompt=mastermind_prompt(request, today),
            schema=TaskPlan,
            temperature=0.3,
        )
        return normalize_task_plan(plan, request)


def default_task_plan(request: EventRequest) -> TaskPlan:
    """A sensible plan used when Mastermind is unavailable."""
    label = request.event_type.label
    return TaskPlan(
        steps=[
            TaskStep(
                id="default-schedule",
                title="Draft the event-day run-sheet",
                deliverable="schedule",
                instructions=f"Create a realistic run-sheet for a {label} with "
                f"{request.guests} guests, including setup and breaks.",
            ),
            TaskStep(
                id="default-budget",
                title="Split the budget across categories",
                deliverable="budget",
                instructions=f"Allocate the {request.currency} {request.budget} budget across the "
                f"main costs of a {label}, with a contingency reserve.",
            ),
            TaskStep(
                id="default-checklist",
                title="Build the preparation checklist",
                deliverable="checklist",
                instructions="List every booking, purchase and safety task with due dates, "
                "covering each budget category.",
                depends_on=["default-budget"],
            ),
        ]
    )


def normalize_task_plan(plan: TaskPlan, request: EventRequest) -> TaskPlan:
    """Drop duplicate steps and dangling dependencies, and add any missing deliverable."""
    seen: set[str] = set()
    steps: list[TaskStep] = []
    for step in plan.steps:
        if step.id not in seen:
            seen.add(step.id)
            steps.append(step)
    steps = [
        step.model_copy(
            update={"depends_on": [d for d in step.depends_on if d in seen and d != step.id]}
        )
        for step in steps
    ]
    defaults = {step.deliverable: step for step in default_task_plan(request).steps}
    missing = [d for d in DELIVERABLES if not any(s.deliverable == d for s in steps)]
    kept = steps[: MAX_STEPS - len(missing)]
    added = [defaults[d].model_copy(update={"depends_on": []}) for d in missing]
    return TaskPlan(steps=[*kept, *added])


def execution_waves(plan: TaskPlan) -> list[list[Deliverable]]:
    """Group deliverables into waves: each wave only depends on earlier waves.

    Deliverables in the same wave run in parallel. A dependency cycle is broken by running
    the remaining deliverables together.
    """
    owner = {step.id: step.deliverable for step in plan.steps}
    needs: dict[Deliverable, set[Deliverable]] = {d: set() for d in DELIVERABLES}
    for step in plan.steps:
        for dependency in step.depends_on:
            other = owner.get(dependency)
            if other is not None and other != step.deliverable:
                needs[step.deliverable].add(other)
    waves: list[list[Deliverable]] = []
    done: set[Deliverable] = set()
    while len(done) < len(DELIVERABLES):
        remaining = [d for d in DELIVERABLES if d not in done]
        ready = [d for d in remaining if needs[d] <= done] or remaining
        waves.append(ready)
        done.update(ready)
    return waves
