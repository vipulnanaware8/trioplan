"""T19-T21 and C4: checklist validators, plus the combined run_all_checks."""

from datetime import timedelta

from app.models.plan import Budget, BudgetLine, Checklist, ChecklistItem
from app.validators import run_all_checks
from app.validators.checklist import check_checklist
from tests.factories import (
    EVENT_DATE,
    TODAY,
    good_budget,
    good_checklist,
    good_draft,
    make_request,
)


def task(item: str, category: str = "General", due: int = 5) -> ChecklistItem:
    return ChecklistItem(
        item=item, category=category, due_date=EVENT_DATE - timedelta(days=due), priority="low"
    )


def test_good_checklist_has_no_issues() -> None:
    assert check_checklist(good_checklist(), good_budget(), make_request(), TODAY) == []


def test_t19_budget_category_without_task_is_major() -> None:
    budget = Budget(lines=[*good_budget().lines, BudgetLine(category="Photography", amount=1)])

    issues = check_checklist(good_checklist(), budget, make_request(), TODAY)

    assert [(i.code, i.severity) for i in issues] == [("C1", "major")]
    assert "Photography" in issues[0].message


def test_category_matched_by_significant_word() -> None:
    budget = Budget(lines=[BudgetLine(category="Food & Catering", amount=1)])
    checklist = Checklist(items=[*good_checklist().items, task("Confirm menu", "Food")])

    issues = check_checklist(checklist, budget, make_request(), TODAY)

    assert "C1" not in [i.code for i in issues]


def test_t20_due_date_after_event_is_major() -> None:
    checklist = Checklist(items=[*good_checklist().items, task("Send thank-you notes", due=-2)])

    issues = check_checklist(checklist, good_budget(), make_request(), TODAY)

    assert [i.code for i in issues] == ["C2"]


def test_due_date_in_past_is_major() -> None:
    late = task("Book caterer").model_copy(update={"due_date": TODAY - timedelta(days=1)})
    checklist = Checklist(items=[*good_checklist().items, late])

    issues = check_checklist(checklist, good_budget(), make_request(), TODAY)

    assert [i.code for i in issues] == ["C2"]


def test_t21_college_fest_without_permission_task_is_major() -> None:
    request = make_request(event_type="college_fest")

    issues = check_checklist(good_checklist(), good_budget(), request, TODAY)

    c3 = [i for i in issues if i.code == "C3"]
    assert len(c3) == 2  # permission and security
    assert any("permission" in i.message for i in c3)


def test_missing_first_aid_is_flagged_for_every_event() -> None:
    items = [i for i in good_checklist().items if "first aid" not in i.item]

    issues = check_checklist(Checklist(items=items), good_budget(), make_request(), TODAY)

    assert [i.code for i in issues] == ["C3"]


def test_c4_duplicate_task_is_minor() -> None:
    checklist = Checklist(items=[*good_checklist().items, task("book the venue ", "Venue")])

    issues = check_checklist(checklist, good_budget(), make_request(), TODAY)

    assert [(i.code, i.severity) for i in issues] == [("C4", "minor")]


def test_run_all_checks_passes_good_draft() -> None:
    assert run_all_checks(good_draft(), make_request(), TODAY) == []


def test_run_all_checks_combines_sections() -> None:
    draft = good_draft()
    bad_budget = Budget(lines=[*draft.budget.lines, BudgetLine(category="Decor", amount=-5)])
    draft = draft.model_copy(update={"budget": bad_budget})

    sections = {issue.section for issue in run_all_checks(draft, make_request(), TODAY)}

    assert sections == {"budget", "checklist"}
