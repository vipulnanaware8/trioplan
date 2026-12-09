"""Safe automatic repairs, applied only after the last review round still finds problems.

Each repair is conservative and logged, so the user can see exactly what was changed.
"""

from datetime import date
from math import ceil

from app.core.clock import (
    LAST_MINUTE_OF_DAY,
    clamp_date,
    days_before,
    from_minutes,
    to_minutes,
)
from app.domain import MIN_CONTINGENCY_SHARE, contains_any, essentials_for, is_contingency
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
from app.validators.checklist import category_is_covered, item_text

DEFAULT_SLOT_MINUTES = 30


def auto_repair(
    draft: PlanDraft, request: EventRequest, today: date
) -> tuple[PlanDraft, list[str]]:
    """Repair a draft and return it with a human-readable log of every change."""
    budget, budget_log = repair_budget(draft.budget, request.budget)
    schedule, schedule_log = repair_schedule(draft.schedule)
    checklist, checklist_log = repair_checklist(draft.checklist, budget, request, today)
    repaired = PlanDraft(schedule=schedule, budget=budget, checklist=checklist)
    return repaired, [*budget_log, *schedule_log, *checklist_log]


def _merge_lines(lines: list[BudgetLine], log: list[str]) -> list[BudgetLine]:
    """Drop non-positive lines and merge duplicate categories."""
    merged: dict[str, BudgetLine] = {}
    for line in lines:
        if line.amount <= 0:
            log.append(f"Removed budget line '{line.category}' with a non-positive amount.")
            continue
        key = line.category.strip().lower()
        if key in merged:
            total = merged[key].amount + line.amount
            merged[key] = merged[key].model_copy(update={"amount": total})
            log.append(f"Merged duplicate budget category '{line.category}'.")
        else:
            merged[key] = line
    return list(merged.values())


def repair_budget(budget: Budget, total: int) -> tuple[Budget, list[str]]:
    """Make allocations add up exactly to the total, with a contingency of at least 5%."""
    log: list[str] = []
    lines = _merge_lines(budget.lines, log)
    contingency = next((line for line in lines if is_contingency(line.category)), None)
    others = [line for line in lines if line is not contingency]
    current_sum = sum(line.amount for line in lines) or 1
    reserve = ceil(total * MIN_CONTINGENCY_SHARE)
    if contingency is not None:
        reserve = max(reserve, contingency.amount * total // current_sum)
    distributable = total - reserve
    others_sum = sum(line.amount for line in others) or 1
    scaled = [
        line.model_copy(update={"amount": line.amount * distributable // others_sum})
        for line in others
    ]
    scaled = [line for line in scaled if line.amount > 0]
    reserve = total - sum(line.amount for line in scaled)
    base = contingency or BudgetLine(
        category="Contingency", amount=0, rationale="Reserve for unexpected costs."
    )
    reserve_line = base.model_copy(update={"amount": reserve})
    repaired = Budget(lines=[*scaled, reserve_line])
    if [line.amount for line in repaired.lines] != [line.amount for line in budget.lines]:
        log.append(f"Rescaled the budget to total exactly {total:,} (contingency {reserve:,}).")
    return repaired, log


def repair_schedule(schedule: Schedule) -> tuple[Schedule, list[str]]:
    """Sort slots, fix slots that end before they start, and push overlapping slots later."""
    log: list[str] = []
    repaired: list[ScheduleItem] = []
    cursor = 0
    for item in sorted(schedule.items, key=lambda slot: to_minutes(slot.start)):
        start, end = to_minutes(item.start), to_minutes(item.end)
        length = end - start
        if length <= 0:
            length = DEFAULT_SLOT_MINUTES
            log.append(f"Fixed the end time of '{item.activity}'.")
        if repaired and start < cursor:
            start = cursor
            log.append(f"Moved '{item.activity}' to {from_minutes(start)} to remove an overlap.")
        if start >= LAST_MINUTE_OF_DAY:
            log.append(f"Removed '{item.activity}' because it no longer fits before midnight.")
            continue
        end = min(start + length, LAST_MINUTE_OF_DAY)
        repaired.append(
            item.model_copy(update={"start": from_minutes(start), "end": from_minutes(end)})
        )
        cursor = end
    return (Schedule(items=repaired), log) if repaired else (schedule, log)


def repair_checklist(
    checklist: Checklist, budget: Budget, request: EventRequest, today: date
) -> tuple[Checklist, list[str]]:
    """Remove duplicates, fix due dates, and add missing essentials and category tasks."""
    log: list[str] = []
    items = _dedupe_and_fix_dates(checklist.items, request.event_date, today, log)
    for essential in essentials_for(request.event_type):
        if not any(contains_any(item_text(item), essential.keywords) for item in items):
            due = days_before(request.event_date, 3, today)
            items.append(
                ChecklistItem(
                    item=essential.item, category=essential.category, due_date=due, priority="high"
                )
            )
            log.append(f"Added missing essential task '{essential.item}'.")
    for line in budget.lines:
        if not is_contingency(line.category) and not category_is_covered(line.category, items):
            task = f"Book and confirm {line.category}"
            due = days_before(request.event_date, 7, today)
            items.append(
                ChecklistItem(item=task, category=line.category, due_date=due, priority="medium")
            )
            log.append(f"Added task '{task}' to cover the budget.")
    return Checklist(items=items), log


def _dedupe_and_fix_dates(
    items: list[ChecklistItem], event_date: date, today: date, log: list[str]
) -> list[ChecklistItem]:
    """Drop repeated tasks and move due dates into [today, event_date]."""
    kept: list[ChecklistItem] = []
    seen: set[str] = set()
    for item in items:
        key = item.item.strip().lower()
        if key in seen:
            log.append(f"Removed duplicate checklist task '{item.item}'.")
            continue
        seen.add(key)
        fixed_due = clamp_date(item.due_date, today, event_date)
        if fixed_due != item.due_date:
            log.append(f"Moved the due date of '{item.item}' into the planning window.")
        kept.append(item.model_copy(update={"due_date": fixed_due}))
    return kept
