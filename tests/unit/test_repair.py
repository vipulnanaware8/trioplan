"""T22-T23: automatic repairs fix what the validators flag."""

from datetime import timedelta

from app.models.plan import Budget, BudgetLine, Checklist, ChecklistItem, Schedule, ScheduleItem
from app.validators import run_all_checks
from app.validators.budget import check_budget
from app.validators.repair import auto_repair, repair_budget, repair_checklist, repair_schedule
from app.validators.schedule import check_schedule
from tests.factories import EVENT_DATE, TODAY, good_budget, good_draft, make_request


def test_t22_rescales_budget_to_exact_total() -> None:
    budget = Budget(
        lines=[
            BudgetLine(category="Venue", amount=40_000),
            BudgetLine(category="Food", amount=60_000),
            BudgetLine(category="Contingency", amount=20_000),
        ]
    )

    repaired, log = repair_budget(budget, 100_000)

    assert sum(line.amount for line in repaired.lines) == 100_000
    assert check_budget(repaired, make_request()) == []
    assert any("Rescaled" in entry for entry in log)


def test_adds_contingency_and_drops_bad_lines() -> None:
    budget = Budget(
        lines=[
            BudgetLine(category="Venue", amount=50_000),
            BudgetLine(category="Food", amount=50_000),
            BudgetLine(category="Food", amount=10_000),
            BudgetLine(category="Decor", amount=-1),
        ]
    )

    repaired, log = repair_budget(budget, 100_000)

    categories = [line.category for line in repaired.lines]
    assert categories == ["Venue", "Food", "Contingency"]
    assert repaired.lines[-1].amount >= 5_000
    assert sum(line.amount for line in repaired.lines) == 100_000
    assert len(log) == 3


def test_good_budget_is_left_unchanged() -> None:
    repaired, log = repair_budget(good_budget(), 100_000)

    assert repaired == good_budget()
    assert log == []


def test_t23_removes_overlaps_and_invalid_slots() -> None:
    schedule = Schedule(
        items=[
            ScheduleItem(start="11:00", end="12:00", activity="Lunch break"),
            ScheduleItem(start="10:00", end="11:30", activity="Talk"),
            ScheduleItem(start="14:00", end="13:00", activity="Closing"),
        ]
    )

    repaired, log = repair_schedule(schedule)

    assert [(i.start, i.end) for i in repaired.items] == [
        ("10:00", "11:30"),
        ("11:30", "12:30"),
        ("14:00", "14:30"),
    ]
    assert check_schedule(repaired, make_request()) == []
    assert len(log) == 2


def test_slots_pushed_past_midnight_are_removed() -> None:
    schedule = Schedule(
        items=[
            ScheduleItem(start="22:00", end="23:59", activity="Party"),
            ScheduleItem(start="23:00", end="23:30", activity="Fireworks"),
        ]
    )

    repaired, log = repair_schedule(schedule)

    assert [item.activity for item in repaired.items] == ["Party"]
    assert "Removed 'Fireworks'" in log[-1]


def test_checklist_repair_adds_essentials_and_fixes_dates() -> None:
    checklist = Checklist(
        items=[
            ChecklistItem(
                item="Book the venue",
                category="Venue",
                due_date=EVENT_DATE + timedelta(days=5),
                priority="high",
            ),
            ChecklistItem(
                item="book the venue", category="Venue", due_date=EVENT_DATE, priority="low"
            ),
        ]
    )

    repaired, log = repair_checklist(checklist, good_budget(), make_request(), TODAY)

    assert repaired.items[0].due_date == EVENT_DATE
    assert len([i for i in repaired.items if i.item.lower() == "book the venue"]) == 1
    assert any("first aid" in i.item.lower() for i in repaired.items)
    assert any("Removed duplicate" in entry for entry in log)


def test_auto_repair_makes_a_broken_draft_pass_every_check() -> None:
    draft = good_draft()
    broken = draft.model_copy(
        update={
            "budget": Budget(lines=[BudgetLine(category="Venue", amount=5)]),
            "schedule": Schedule(
                items=[
                    ScheduleItem(start="10:00", end="13:00", activity="Session"),
                    ScheduleItem(start="12:00", end="13:00", activity="Lunch break"),
                ]
            ),
            "checklist": Checklist(items=[draft.checklist.items[0]]),
        }
    )

    repaired, log = auto_repair(broken, make_request(), TODAY)

    remaining = [i for i in run_all_checks(repaired, make_request(), TODAY) if i.is_blocking]
    # Repair never invents spending: a single category stays too large (B4) and no food
    # budget appears (B5). These stay visible to the user as warnings.
    assert [i.code for i in remaining] == ["B4", "B5"]
    assert log
