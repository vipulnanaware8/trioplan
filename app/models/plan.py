"""Models for agent outputs, review results and the final plan response."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.models.request import EventRequest

Deliverable = Literal["schedule", "budget", "checklist"]
DELIVERABLES: tuple[Deliverable, ...] = ("schedule", "budget", "checklist")
Severity = Literal["critical", "major", "minor"]
BLOCKING_SEVERITIES: frozenset[Severity] = frozenset({"critical", "major"})
PlanMode = Literal["ai", "partial_fallback", "fallback"]

HHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="24-hour HH:MM")]
ShortText = Annotated[str, Field(min_length=1, max_length=160)]
LongText = Annotated[str, Field(min_length=1, max_length=600)]


# --- Mastermind output -------------------------------------------------------------------
class TaskStep(BaseModel):
    """One step of the plan, assigned by Mastermind to Workhorse."""

    id: str = Field(min_length=1, max_length=20)
    title: ShortText
    deliverable: Deliverable
    assigned_to: Literal["workhorse"] = "workhorse"
    instructions: LongText
    depends_on: list[str] = Field(default_factory=list, max_length=8)


class TaskPlan(BaseModel):
    """Mastermind's breakdown of the work."""

    steps: list[TaskStep] = Field(min_length=1, max_length=8)

    def steps_for(self, deliverable: Deliverable) -> list[TaskStep]:
        """Return the steps that produce the given deliverable."""
        return [step for step in self.steps if step.deliverable == deliverable]


# --- Workhorse output --------------------------------------------------------------------
class ScheduleItem(BaseModel):
    """One slot of the event-day run-sheet."""

    start: HHMM
    end: HHMM
    activity: ShortText
    owner: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=300)


class Schedule(BaseModel):
    """Event-day run-sheet."""

    items: list[ScheduleItem] = Field(min_length=1, max_length=40)


class BudgetLine(BaseModel):
    """One budget category. Amounts are whole currency units; sign is checked by validators."""

    category: str = Field(min_length=1, max_length=60)
    amount: int
    rationale: str = Field(default="", max_length=300)


class Budget(BaseModel):
    """Budget split across categories."""

    lines: list[BudgetLine] = Field(min_length=1, max_length=20)


class ChecklistItem(BaseModel):
    """One preparation task with a due date."""

    item: ShortText
    category: str = Field(min_length=1, max_length=60)
    due_date: date
    priority: Literal["high", "medium", "low"]


class Checklist(BaseModel):
    """Preparation checklist."""

    items: list[ChecklistItem] = Field(min_length=1, max_length=80)


Section = Schedule | Budget | Checklist
SECTION_MODELS: dict[Deliverable, type[Section]] = {
    "schedule": Schedule,
    "budget": Budget,
    "checklist": Checklist,
}


class PlanDraft(BaseModel):
    """The three deliverables together. Field names match `Deliverable` values."""

    schedule: Schedule
    budget: Budget
    checklist: Checklist


# --- Devil's Advocate output -------------------------------------------------------------
class Issue(BaseModel):
    """A mistake or risk found in a draft."""

    code: str
    section: Deliverable | Literal["general"]
    severity: Severity
    message: str
    suggested_fix: str
    source: Literal["rule", "llm"] = "rule"

    @property
    def is_blocking(self) -> bool:
        """True when the issue must be fixed before the plan can be approved."""
        return self.severity in BLOCKING_SEVERITIES


class RiskFinding(BaseModel):
    """A risk reported by the LLM reviewer (converted to an `Issue` by the agent)."""

    section: Deliverable
    severity: Severity
    message: LongText
    suggested_fix: LongText


class RiskReport(BaseModel):
    """The LLM reviewer's findings."""

    findings: list[RiskFinding] = Field(default_factory=list, max_length=8)


class Review(BaseModel):
    """Result of one review round."""

    round: int = Field(ge=1)
    issues: list[Issue]
    verdict: Literal["approved", "revise"]

    def failing_sections(self) -> list[Deliverable]:
        """Deliverables with at least one blocking issue, in canonical order."""
        failing = {issue.section for issue in self.issues if issue.is_blocking}
        return [section for section in DELIVERABLES if section in failing]


def verdict_for(issues: list[Issue]) -> Literal["approved", "revise"]:
    """A draft is approved only when it has no critical or major issues."""
    return "revise" if any(issue.is_blocking for issue in issues) else "approved"


# --- Final response ------------------------------------------------------------------------
class PlanResponse(BaseModel):
    """The checked plan plus a full audit trail of how it was produced."""

    request: EventRequest
    tasks: list[TaskStep]
    plan: PlanDraft
    reviews: list[Review]
    warnings: list[Issue]
    repairs: list[str]
    mode: PlanMode
    duration_ms: int = Field(ge=0)
