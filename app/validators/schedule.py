"""Schedule checks S1-S4. Pure functions: a schedule and request in, a list of issues out."""

from itertools import pairwise

from app.core.clock import from_minutes, to_minutes
from app.domain import (
    BREAK_KEYWORDS,
    BREAK_REQUIRED_AFTER_HOURS,
    SETUP_ALLOWANCE_MINUTES,
    TEARDOWN_ALLOWANCE_MINUTES,
    contains_any,
)
from app.models.plan import Issue, Schedule, ScheduleItem
from app.models.request import EventRequest


def check_schedule(schedule: Schedule, request: EventRequest) -> list[Issue]:
    """Run every schedule check."""
    valid = [item for item in schedule.items if _is_valid_slot(item)]
    invalid = [item for item in schedule.items if not _is_valid_slot(item)]
    return [
        *(_invalid_slot(item) for item in invalid),
        *_check_overlaps(valid),
        *_check_window(valid, request),
        *_check_breaks(schedule, request),
    ]


def _is_valid_slot(item: ScheduleItem) -> bool:
    return to_minutes(item.end) > to_minutes(item.start)


def _label(item: ScheduleItem) -> str:
    return f"'{item.activity}' ({item.start}-{item.end})"


def _invalid_slot(item: ScheduleItem) -> Issue:
    """S1: a slot must end after it starts."""
    return Issue(
        code="S1",
        section="schedule",
        severity="critical",
        message=f"{_label(item)} ends before or when it starts.",
        suggested_fix="Give the slot an end time later than its start time.",
    )


def _check_overlaps(items: list[ScheduleItem]) -> list[Issue]:
    """S2: slots must not overlap."""
    ordered = sorted(items, key=lambda item: to_minutes(item.start))
    return [
        Issue(
            code="S2",
            section="schedule",
            severity="critical",
            message=f"{_label(current)} overlaps {_label(previous)}.",
            suggested_fix=f"Start '{current.activity}' at {previous.end} or later.",
        )
        for previous, current in pairwise(ordered)
        if to_minutes(current.start) < to_minutes(previous.end)
    ]


def _check_window(items: list[ScheduleItem], request: EventRequest) -> list[Issue]:
    """S3: slots must fit the event window, allowing time for setup and teardown."""
    earliest = request.start_minutes - SETUP_ALLOWANCE_MINUTES
    latest = request.end_minutes + TEARDOWN_ALLOWANCE_MINUTES
    window = f"{from_minutes(request.start_minutes)}-{from_minutes(request.end_minutes)}"
    return [
        Issue(
            code="S3",
            section="schedule",
            severity="major",
            message=f"{_label(item)} falls outside the event window of {window}.",
            suggested_fix="Move the slot inside the event hours or remove it.",
        )
        for item in items
        if to_minutes(item.start) < earliest or to_minutes(item.end) > latest
    ]


def _check_breaks(schedule: Schedule, request: EventRequest) -> list[Issue]:
    """S4: events longer than a few hours need at least one break or meal."""
    if request.duration_hours <= BREAK_REQUIRED_AFTER_HOURS:
        return []
    if any(contains_any(item.activity, BREAK_KEYWORDS) for item in schedule.items):
        return []
    return [
        Issue(
            code="S4",
            section="schedule",
            severity="minor",
            message=f"A {request.duration_hours}-hour event has no break or meal slot.",
            suggested_fix="Add a refreshment or meal break.",
        )
    ]
