"""Turns the reviewed draft into the final response: auto-repair if needed, then assemble."""

from datetime import date

from app.core.clock import to_minutes
from app.models.plan import (
    DELIVERABLES,
    Deliverable,
    PlanDraft,
    PlanMode,
    PlanResponse,
    Review,
    Schedule,
    TaskPlan,
)
from app.models.request import EventRequest
from app.validators import run_all_checks
from app.validators.repair import auto_repair


def finalise_plan(
    draft: PlanDraft,
    *,
    tasks: TaskPlan,
    reviews: list[Review],
    request: EventRequest,
    today: date,
    fallback_sections: set[Deliverable],
    duration_ms: int,
) -> PlanResponse:
    """Build the response. If the last review still failed, repair safely first.

    Anything repair cannot fix (and every model-found risk) is returned as a warning, so the
    user always sees the remaining problems instead of a falsely "perfect" plan.
    """
    last = reviews[-1]
    repairs: list[str] = []
    warnings = list(last.issues)
    if last.verdict == "revise":
        draft, repairs = auto_repair(draft, request, today)
        model_issues = [issue for issue in last.issues if issue.source == "llm"]
        warnings = [*run_all_checks(draft, request, today), *model_issues]
    ordered = sorted(draft.schedule.items, key=lambda item: to_minutes(item.start))
    return PlanResponse(
        request=request,
        tasks=tasks.steps,
        plan=draft.model_copy(update={"schedule": Schedule(items=ordered)}),
        reviews=reviews,
        warnings=warnings,
        repairs=repairs,
        mode=plan_mode(fallback_sections),
        duration_ms=duration_ms,
    )


def plan_mode(fallback_sections: set[Deliverable]) -> PlanMode:
    """'ai' when every deliverable came from the model, 'fallback' when none did."""
    if not fallback_sections:
        return "ai"
    return "fallback" if fallback_sections >= set(DELIVERABLES) else "partial_fallback"
