"""Builders for valid test data. Tests start from a valid object and break one thing."""

from datetime import timedelta
from typing import Any

from app.core.clock import today_ist
from app.models.plan import (
    Budget,
    BudgetLine,
    Checklist,
    ChecklistItem,
    PlanDraft,
    Schedule,
    ScheduleItem,
)
from app.models.request import EventRequest

TODAY = today_ist()
EVENT_DATE = TODAY + timedelta(days=30)


def request_data(**overrides: Any) -> dict[str, Any]:
    """Raw request payload for a 50-guest workshop with a budget of 100,000."""
    data: dict[str, Any] = {
        "event_type": "workshop",
        "event_date": EVENT_DATE,
        "budget": 100_000,
        "guests": 50,
    }
    data.update(overrides)
    return data


def make_request(**overrides: Any) -> EventRequest:
    """A valid request; 10:00 start, 6 hours long."""
    return EventRequest.model_validate(request_data(**overrides))


def good_schedule() -> Schedule:
    return Schedule(
        items=[
            ScheduleItem(start="09:00", end="10:00", activity="Venue setup"),
            ScheduleItem(start="10:00", end="12:00", activity="Session 1"),
            ScheduleItem(start="12:00", end="13:00", activity="Lunch break"),
            ScheduleItem(start="13:00", end="16:00", activity="Hands-on session"),
        ]
    )


def good_budget() -> Budget:
    return Budget(
        lines=[
            BudgetLine(category="Venue", amount=25_000, rationale="Hall for 50"),
            BudgetLine(category="Food & Refreshments", amount=35_000, rationale="Lunch, tea"),
            BudgetLine(category="Speaker Honorarium", amount=20_000, rationale="Two speakers"),
            BudgetLine(category="AV Equipment", amount=10_000, rationale="Projector, mics"),
            BudgetLine(category="Contingency", amount=10_000, rationale="Unexpected costs"),
        ]
    )


def short_budget() -> Budget:
    """Good budget except it is 1,000 under the total (fails B1)."""
    lines = good_budget().lines
    lines[0] = lines[0].model_copy(update={"amount": 24_000})
    return Budget(lines=lines)


def good_checklist() -> Checklist:
    def task(item: str, category: str, days_before: int) -> ChecklistItem:
        due = EVENT_DATE - timedelta(days=days_before)
        return ChecklistItem(item=item, category=category, due_date=due, priority="high")

    return Checklist(
        items=[
            task("Book the venue", "Venue", 20),
            task("Order lunch and tea for 50", "Food & Refreshments", 10),
            task("Confirm both speakers", "Speaker Honorarium", 14),
            task("Rent AV equipment", "AV Equipment", 7),
            task("Prepare participation certificates", "Certificates", 3),
            task("Test projector, microphone and sound system", "AV Equipment", 1),
            task("Pack a first aid kit", "Safety", 1),
        ]
    )


def good_draft() -> PlanDraft:
    """A draft that passes every deterministic check for `make_request()`."""
    return PlanDraft(schedule=good_schedule(), budget=good_budget(), checklist=good_checklist())
