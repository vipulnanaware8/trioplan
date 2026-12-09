"""T24: the offline planner always produces a plan that passes every blocking check."""

from datetime import time

import pytest

from app.fallback import fallback_draft, fallback_schedule, fallback_section
from app.models.plan import Budget, Checklist, Schedule
from app.models.request import EventType
from app.validators import run_all_checks
from tests.factories import TODAY, make_request


@pytest.mark.parametrize("event_type", list(EventType))
@pytest.mark.parametrize(
    ("budget", "guests"), [(5_000, 10), (100_000, 50), (2_000_000, 800), (500, 1)]
)
def test_t24_fallback_plan_passes_all_blocking_checks(
    event_type: EventType, budget: int, guests: int
) -> None:
    request = make_request(event_type=event_type.value, budget=budget, guests=guests)

    issues = run_all_checks(fallback_draft(request, TODAY), request, TODAY)

    assert [i.code for i in issues if i.is_blocking] == []


@pytest.mark.parametrize(
    ("start", "hours"), [(time(0, 30), 4), (time(23, 0), 1), (time(18, 0), 6), (time(8, 0), 16)]
)
def test_fallback_schedule_fits_unusual_hours(start: time, hours: int) -> None:
    request = make_request(start_time=start, duration_hours=hours)

    issues = run_all_checks(fallback_draft(request, TODAY), request, TODAY)

    assert [i.code for i in issues if i.is_blocking] == []


def test_very_short_event_gets_a_single_main_slot() -> None:
    schedule = fallback_schedule(make_request(start_time=time(23, 0), duration_hours=1))

    assert [item.activity for item in schedule.items] == [
        "Venue setup and final checks",
        "Main event",
    ]


def test_event_today_has_due_dates_today() -> None:
    request = make_request(event_date=TODAY)

    draft = fallback_draft(request, TODAY)

    assert {item.due_date for item in draft.checklist.items} == {TODAY}


def test_fallback_section_returns_the_requested_type() -> None:
    request = make_request()

    assert isinstance(fallback_section("schedule", request, TODAY, {}), Schedule)
    assert isinstance(fallback_section("budget", request, TODAY, {}), Budget)
    assert isinstance(fallback_section("checklist", request, TODAY, {}), Checklist)


def test_fallback_checklist_follows_the_current_budget() -> None:
    request = make_request()
    budget = Budget.model_validate({"lines": [{"category": "Fireworks", "amount": 100_000}]})

    checklist = fallback_section("checklist", request, TODAY, {"budget": budget})

    assert isinstance(checklist, Checklist)
    assert any("Fireworks" in item.item for item in checklist.items)
