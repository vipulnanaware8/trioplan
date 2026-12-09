"""Deterministic offline planner.

Used when no API key is configured or the model fails, so the app always returns a usable
plan. Its output passes every deterministic check (verified for every event type in tests).
"""

from datetime import date

from app.core.clock import LAST_MINUTE_OF_DAY, days_before, from_minutes
from app.domain import essentials_for, is_contingency
from app.fallback_templates import BUDGET_TEMPLATES, SCHEDULE_TEMPLATES
from app.models.plan import (
    Budget,
    BudgetLine,
    Checklist,
    ChecklistItem,
    Deliverable,
    PlanDraft,
    Schedule,
    ScheduleItem,
    Section,
)
from app.models.request import EventRequest

SETUP_MINUTES = 60
MIN_SLOT_MINUTES = 15


def fallback_budget(request: EventRequest) -> Budget:
    """Split the budget by fixed percentages, with the remainder as contingency."""
    lines = [
        BudgetLine(category=category, amount=request.budget * percent // 100, rationale=why)
        for category, percent, why in BUDGET_TEMPLATES[request.event_type]
    ]
    reserve = request.budget - sum(line.amount for line in lines)
    lines.append(BudgetLine(category="Contingency", amount=reserve, rationale="Unexpected costs."))
    return Budget(lines=lines)


def fallback_schedule(request: EventRequest) -> Schedule:
    """Spread the template activities across the event window, after a setup slot."""
    start = request.start_minutes
    end = min(request.end_minutes, LAST_MINUTE_OF_DAY)
    items: list[ScheduleItem] = []
    if start >= SETUP_MINUTES:
        items.append(
            ScheduleItem(
                start=from_minutes(start - SETUP_MINUTES),
                end=from_minutes(start),
                activity="Venue setup and final checks",
                owner="Organising team",
            )
        )
    template = SCHEDULE_TEMPLATES[request.event_type]
    if end - start < MIN_SLOT_MINUTES * len(template):
        template = (("Main event", 1),)
    total_weight = sum(weight for _, weight in template)
    elapsed = 0
    for activity, weight in template:
        slot_start = start + round((end - start) * elapsed / total_weight)
        elapsed += weight
        slot_end = start + round((end - start) * elapsed / total_weight)
        items.append(
            ScheduleItem(
                start=from_minutes(slot_start), end=from_minutes(slot_end), activity=activity
            )
        )
    return Schedule(items=items)


def fallback_checklist(request: EventRequest, budget: Budget, today: date) -> Checklist:
    """One task per budget category, the event-type essentials and a coordination task."""
    spending = [line for line in budget.lines if not is_contingency(line.category)]
    items = [
        ChecklistItem(
            item=f"Book and confirm {line.category}",
            category=line.category,
            due_date=days_before(request.event_date, 14 if index < 2 else 7, today),
            priority="high" if index < 2 else "medium",
        )
        for index, line in enumerate(spending)
    ]
    items += [
        ChecklistItem(
            item=essential.item,
            category=essential.category,
            due_date=days_before(request.event_date, 3, today),
            priority="high",
        )
        for essential in essentials_for(request.event_type)
    ]
    items.append(
        ChecklistItem(
            item="Share the final schedule with the team and volunteers",
            category="Coordination",
            due_date=days_before(request.event_date, 1, today),
            priority="medium",
        )
    )
    return Checklist(items=items)


def fallback_section(
    deliverable: Deliverable,
    request: EventRequest,
    today: date,
    context: dict[Deliverable, Section],
) -> Section:
    """Build one deliverable offline, reusing the current budget for the checklist if present."""
    if deliverable == "schedule":
        return fallback_schedule(request)
    if deliverable == "budget":
        return fallback_budget(request)
    budget = context.get("budget")
    if not isinstance(budget, Budget):
        budget = fallback_budget(request)
    return fallback_checklist(request, budget, today)


def fallback_draft(request: EventRequest, today: date) -> PlanDraft:
    """A complete offline plan."""
    budget = fallback_budget(request)
    return PlanDraft(
        schedule=fallback_schedule(request),
        budget=budget,
        checklist=fallback_checklist(request, budget, today),
    )
