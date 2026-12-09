"""Checklist checks C1-C4. Pure functions: a checklist and context in, a list of issues out."""

from datetime import date

from app.domain import category_keywords, contains_any, essentials_for, is_contingency
from app.models.plan import Budget, Checklist, ChecklistItem, Issue
from app.models.request import EventRequest


def check_checklist(
    checklist: Checklist, budget: Budget, request: EventRequest, today: date
) -> list[Issue]:
    """Run every checklist check."""
    return [
        *_check_coverage(checklist, budget),
        *_check_due_dates(checklist, request, today),
        *_check_essentials(checklist, request),
        *_check_duplicates(checklist),
    ]


def item_text(item: ChecklistItem) -> str:
    """Searchable text of a checklist item: its description and category."""
    return f"{item.item} {item.category}"


def category_is_covered(category: str, items: list[ChecklistItem]) -> bool:
    """True when at least one checklist item relates to the budget category."""
    keywords = tuple(category_keywords(category))
    return any(contains_any(item_text(item), keywords) for item in items)


def _check_coverage(checklist: Checklist, budget: Budget) -> list[Issue]:
    """C1: every spending category needs at least one task."""
    return [
        Issue(
            code="C1",
            section="checklist",
            severity="major",
            message=f"Budget category '{line.category}' has no checklist task.",
            suggested_fix=f"Add a task to book or confirm '{line.category}'.",
        )
        for line in budget.lines
        if not is_contingency(line.category)
        and not category_is_covered(line.category, checklist.items)
    ]


def _check_due_dates(checklist: Checklist, request: EventRequest, today: date) -> list[Issue]:
    """C2: due dates must fall between today and the event date."""
    window = f"{today.isoformat()} to {request.event_date.isoformat()}"
    return [
        Issue(
            code="C2",
            section="checklist",
            severity="major",
            message=f"'{item.item}' is due on {item.due_date.isoformat()}, outside {window}.",
            suggested_fix="Set a due date between today and the event date.",
        )
        for item in checklist.items
        if not today <= item.due_date <= request.event_date
    ]


def _check_essentials(checklist: Checklist, request: EventRequest) -> list[Issue]:
    """C3: event-type essentials such as permissions or first aid must be present."""
    return [
        Issue(
            code="C3",
            section="checklist",
            severity="major",
            message=f"Missing an essential task for a {request.event_type.label}: "
            f"{essential.item.lower()}.",
            suggested_fix=f"Add: '{essential.item}'.",
        )
        for essential in essentials_for(request.event_type)
        if not any(contains_any(item_text(item), essential.keywords) for item in checklist.items)
    ]


def _check_duplicates(checklist: Checklist) -> list[Issue]:
    """C4: tasks should not repeat."""
    seen: set[str] = set()
    issues = []
    for item in checklist.items:
        key = item.item.strip().lower()
        if key in seen:
            issues.append(
                Issue(
                    code="C4",
                    section="checklist",
                    severity="minor",
                    message=f"'{item.item}' appears more than once.",
                    suggested_fix="Remove the duplicate task.",
                )
            )
        seen.add(key)
    return issues
