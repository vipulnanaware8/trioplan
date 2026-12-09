"""Budget checks B1-B6. Pure functions: a budget and request in, a list of issues out."""

from math import ceil

from app.domain import (
    MAX_CATEGORY_SHARE,
    MIN_CONTINGENCY_SHARE,
    SUM_TOLERANCE,
    WEDDING_VENUE_MAX_SHARE,
    food_floor_per_guest,
    is_contingency,
    is_food,
)
from app.models.plan import Budget, Issue
from app.models.request import EventRequest, EventType


def check_budget(budget: Budget, request: EventRequest) -> list[Issue]:
    """Run every budget check."""
    return [
        *_check_total(budget, request.budget),
        *_check_positive(budget),
        *_check_contingency(budget, request.budget),
        *_check_concentration(budget, request),
        *_check_food(budget, request),
        *_check_duplicates(budget),
    ]


def _check_total(budget: Budget, total: int) -> list[Issue]:
    """B1: allocations must add up to the total budget."""
    allocated = sum(line.amount for line in budget.lines)
    gap = allocated - total
    if abs(gap) <= SUM_TOLERANCE:
        return []
    direction = "over" if gap > 0 else "under"
    return [
        Issue(
            code="B1",
            section="budget",
            severity="critical",
            message=f"Budget lines add up to {allocated:,}, which is {abs(gap):,} "
            f"{direction} the total budget of {total:,}.",
            suggested_fix=f"Adjust the amounts so they add up to exactly {total:,}.",
        )
    ]


def _check_positive(budget: Budget) -> list[Issue]:
    """B2: every allocation must be greater than zero."""
    return [
        Issue(
            code="B2",
            section="budget",
            severity="critical",
            message=f"'{line.category}' has an allocation of {line.amount:,}.",
            suggested_fix="Give every category a positive amount, or remove it.",
        )
        for line in budget.lines
        if line.amount <= 0
    ]


def _check_contingency(budget: Budget, total: int) -> list[Issue]:
    """B3: a contingency reserve of at least 5% must exist."""
    minimum = ceil(total * MIN_CONTINGENCY_SHARE)
    lines = [line for line in budget.lines if is_contingency(line.category)]
    reserved = sum(line.amount for line in lines)
    if lines and reserved >= minimum:
        return []
    message = (
        f"The contingency reserve is {reserved:,}, below 5% of the budget."
        if lines
        else "There is no contingency line for unexpected costs."
    )
    return [
        Issue(
            code="B3",
            section="budget",
            severity="major",
            message=message,
            suggested_fix=f"Add a 'Contingency' line of at least {minimum:,}.",
        )
    ]


def _check_concentration(budget: Budget, request: EventRequest) -> list[Issue]:
    """B4: no single category should take most of the budget."""
    issues = []
    for line in budget.lines:
        wedding_venue = request.event_type is EventType.WEDDING and "venue" in line.category.lower()
        limit = WEDDING_VENUE_MAX_SHARE if wedding_venue else MAX_CATEGORY_SHARE
        if line.amount > request.budget * limit:
            issues.append(
                Issue(
                    code="B4",
                    section="budget",
                    severity="major",
                    message=f"'{line.category}' takes {line.amount / request.budget:.0%} "
                    f"of the budget (limit {limit:.0%}).",
                    suggested_fix="Rebalance so other essential categories are funded.",
                )
            )
    return issues


def _check_food(budget: Budget, request: EventRequest) -> list[Issue]:
    """B5: food spend per guest should be realistic for the event type."""
    floor = food_floor_per_guest(request)
    if floor <= 0:
        return []
    food = sum(line.amount for line in budget.lines if is_food(line.category))
    per_guest = food / request.guests
    if per_guest >= floor:
        return []
    if request.budget / request.guests >= 3 * floor:
        return [
            Issue(
                code="B5",
                section="budget",
                severity="major",
                message=f"Food budget is {per_guest:,.0f} per guest, below a realistic "
                f"minimum of {floor:,.0f} for a {request.event_type.label}.",
                suggested_fix=f"Raise food to at least {ceil(floor * request.guests):,}.",
            )
        ]
    return [
        Issue(
            code="B5",
            section="general",
            severity="minor",
            message=f"The total budget is tight for {request.guests:,} guests.",
            suggested_fix="Consider fewer guests, a bigger budget or a simpler menu.",
        )
    ]


def _check_duplicates(budget: Budget) -> list[Issue]:
    """B6: category names should be unique."""
    seen: set[str] = set()
    issues = []
    for line in budget.lines:
        key = line.category.strip().lower()
        if key in seen:
            issues.append(
                Issue(
                    code="B6",
                    section="budget",
                    severity="minor",
                    message=f"Category '{line.category}' appears more than once.",
                    suggested_fix="Merge duplicate categories into one line.",
                )
            )
        seen.add(key)
    return issues
