"""T15-T18: schedule validators."""

from datetime import time

from app.models.plan import Schedule, ScheduleItem
from app.validators.schedule import check_schedule
from tests.factories import good_schedule, make_request


def slot(start: str, end: str, activity: str = "Talk") -> ScheduleItem:
    return ScheduleItem(start=start, end=end, activity=activity)


def test_good_schedule_has_no_issues() -> None:
    assert check_schedule(good_schedule(), make_request()) == []


def test_t15_slot_ending_before_it_starts_is_critical() -> None:
    schedule = Schedule(items=[*good_schedule().items, slot("15:00", "14:00", "Closing")])

    issues = check_schedule(schedule, make_request())

    assert [(i.code, i.severity) for i in issues] == [("S1", "critical")]
    assert "Closing" in issues[0].message


def test_t16_overlapping_slots_are_critical() -> None:
    schedule = Schedule(
        items=[slot("10:00", "11:00", "Keynote"), slot("10:30", "12:00", "Lunch break")]
    )

    issues = check_schedule(schedule, make_request())

    assert [i.code for i in issues] == ["S2"]
    assert "Start 'Lunch break' at 11:00" in issues[0].suggested_fix


def test_unsorted_but_non_overlapping_slots_are_fine() -> None:
    schedule = Schedule(items=list(reversed(good_schedule().items)))

    assert check_schedule(schedule, make_request()) == []


def test_t17_slot_outside_event_window_is_major() -> None:
    schedule = Schedule(items=[*good_schedule().items, slot("19:00", "20:00", "After party")])

    issues = check_schedule(schedule, make_request())

    assert [(i.code, i.severity) for i in issues] == [("S3", "major")]


def test_setup_before_start_within_allowance_is_fine() -> None:
    schedule = Schedule(items=[slot("07:00", "10:00", "Setup"), slot("10:00", "12:00", "Lunch")])

    assert check_schedule(schedule, make_request()) == []


def test_t18_long_event_without_break_is_minor() -> None:
    schedule = Schedule(items=[slot("10:00", "13:00"), slot("13:00", "16:00")])

    issues = check_schedule(schedule, make_request())

    assert [(i.code, i.severity) for i in issues] == [("S4", "minor")]


def test_short_event_does_not_need_a_break() -> None:
    request = make_request(start_time=time(18, 0), duration_hours=3)
    schedule = Schedule(items=[slot("18:00", "21:00", "Party")])

    assert check_schedule(schedule, request) == []
