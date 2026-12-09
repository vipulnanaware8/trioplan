"""Deterministic plan checks used by the Devil's Advocate (rule codes B*, S*, C*)."""

from datetime import date

from app.models.plan import Issue, PlanDraft
from app.models.request import EventRequest
from app.validators.budget import check_budget
from app.validators.checklist import check_checklist
from app.validators.schedule import check_schedule


def run_all_checks(draft: PlanDraft, request: EventRequest, today: date) -> list[Issue]:
    """Run every deterministic check on a draft plan."""
    return [
        *check_budget(draft.budget, request),
        *check_schedule(draft.schedule, request),
        *check_checklist(draft.checklist, draft.budget, request, today),
    ]


__all__ = ["check_budget", "check_checklist", "check_schedule", "run_all_checks"]
