"""T26-T31: the Agent Trio loop end to end, with a scripted model."""

from app.agents.llm import LLMError
from app.cache import TTLCache
from app.models.events import AgentEvent
from app.models.plan import Budget, BudgetLine, PlanResponse, RiskFinding, RiskReport
from app.orchestrator import Orchestrator
from tests.factories import TODAY, good_budget, make_request
from tests.fakes import FakeLLM, good_script


def short_budget() -> Budget:
    """Good budget except it is 1,000 under the total (fails B1)."""
    lines = good_budget().lines
    lines[0] = lines[0].model_copy(update={"amount": 24_000})
    return Budget(lines=lines)


def orchestrator(
    llm: FakeLLM | None,
    max_revisions: int = 2,
    cache: TTLCache[PlanResponse] | None = None,
) -> Orchestrator:
    return Orchestrator(llm, max_revisions=max_revisions, today=lambda: TODAY, cache=cache)


async def test_t26_happy_path_is_approved_in_one_round() -> None:
    llm = FakeLLM(good_script())

    result = await orchestrator(llm).run(make_request())

    assert result.mode == "ai"
    assert [r.verdict for r in result.reviews] == ["approved"]
    assert result.warnings == []
    assert result.repairs == []
    assert sorted(llm.calls) == sorted(
        ["mastermind", "schedule", "budget", "checklist", "devils_advocate"]
    )


async def test_t27_devils_advocate_sends_work_back_and_it_gets_fixed() -> None:
    llm = FakeLLM(good_script(budget=[short_budget(), good_budget()]))

    result = await orchestrator(llm).run(make_request())

    assert [r.verdict for r in result.reviews] == ["revise", "approved"]
    assert [i.code for i in result.reviews[0].issues] == ["B1"]
    assert sum(line.amount for line in result.plan.budget.lines) == 100_000
    assert result.repairs == []


async def test_t28_always_wrong_stops_after_max_rounds_and_auto_repairs() -> None:
    llm = FakeLLM(good_script(budget=[short_budget()]))

    result = await orchestrator(llm, max_revisions=2).run(make_request())

    assert [r.verdict for r in result.reviews] == ["revise", "revise", "revise"]
    assert llm.calls.count("budget") == 3
    assert sum(line.amount for line in result.plan.budget.lines) == 100_000
    assert result.repairs
    assert not [w for w in result.warnings if w.is_blocking]


async def test_t29_only_the_failing_section_is_revised() -> None:
    llm = FakeLLM(good_script(budget=[short_budget(), good_budget()]))

    await orchestrator(llm).run(make_request())

    assert llm.calls.count("budget") == 2
    assert llm.calls.count("schedule") == 1
    assert llm.calls.count("checklist") == 1
    revision_prompt = [p for key, p in llm.prompts if key == "budget"][1]
    assert "sent your previous budget back" in revision_prompt
    assert "1,000 under" in revision_prompt


async def test_t30_model_failure_for_one_section_uses_offline_planner() -> None:
    llm = FakeLLM(good_script(budget=[LLMError("bad JSON")]))

    result = await orchestrator(llm).run(make_request())

    assert result.mode == "partial_fallback"
    assert sum(line.amount for line in result.plan.budget.lines) == 100_000
    assert not [w for w in result.warnings if w.is_blocking]


async def test_t31_total_model_outage_returns_offline_plan() -> None:
    llm = FakeLLM({})

    result = await orchestrator(llm).run(make_request())

    assert result.mode == "fallback"
    assert result.reviews[-1].verdict == "approved"


async def test_no_api_key_runs_fully_offline() -> None:
    result = await orchestrator(None).run(make_request(event_type="college_fest"))

    assert result.mode == "fallback"
    assert result.reviews[-1].verdict == "approved"
    assert [t.id for t in result.tasks] == [
        "default-schedule",
        "default-budget",
        "default-checklist",
    ]


async def test_model_risk_finding_sends_its_section_back() -> None:
    risk = RiskFinding(
        section="schedule",
        severity="major",
        message="Outdoor setup during monsoon with no rain cover.",
        suggested_fix="Book a covered venue or tent.",
    )
    llm = FakeLLM(good_script(devils_advocate=[RiskReport(findings=[risk]), RiskReport()]))

    result = await orchestrator(llm).run(make_request())

    assert [r.verdict for r in result.reviews] == ["revise", "approved"]
    assert result.reviews[0].issues[0].source == "llm"
    assert llm.calls.count("schedule") == 2


async def test_unresolved_model_risk_is_shown_as_a_warning() -> None:
    risk = RiskFinding(
        section="checklist",
        severity="major",
        message="No power backup for the sound system.",
        suggested_fix="Rent a generator.",
    )
    llm = FakeLLM(good_script(devils_advocate=[RiskReport(findings=[risk])]))

    result = await orchestrator(llm, max_revisions=1).run(make_request())

    assert [w.message for w in result.warnings] == [risk.message]


async def test_mastermind_failure_still_uses_ai_workhorse() -> None:
    llm = FakeLLM(good_script(mastermind=[LLMError("timeout")]))

    result = await orchestrator(llm).run(make_request())

    assert result.mode == "ai"
    assert result.tasks[0].id == "default-schedule"


async def test_progress_events_are_streamed_in_order() -> None:
    events: list[AgentEvent] = []

    async def collect(event: AgentEvent) -> None:
        events.append(event)

    llm = FakeLLM(good_script(budget=[short_budget(), good_budget()]))
    await orchestrator(llm).run(make_request(), collect)

    kinds = [e.kind for e in events]
    assert kinds[0] == "agent_start"
    assert events[0].agent == "mastermind"
    assert kinds[-1] == "final"
    assert "revision" in kinds
    assert kinds.index("revision") < len(kinds) - 1
    assert all(e.message for e in events)


async def test_repeat_request_is_served_from_cache() -> None:
    llm = FakeLLM(good_script())
    trio = orchestrator(llm, cache=TTLCache[PlanResponse]())

    first = await trio.run(make_request())
    calls_after_first = len(llm.calls)
    second = await trio.run(make_request())

    assert second == first
    assert len(llm.calls) == calls_after_first


async def test_fallback_results_are_not_cached() -> None:
    cache = TTLCache[PlanResponse]()

    await orchestrator(None, cache=cache).run(make_request())

    assert len(cache) == 0


async def test_schedule_is_returned_in_time_order() -> None:
    llm = FakeLLM(good_script())
    result = await orchestrator(llm).run(make_request())

    starts = [item.start for item in result.plan.schedule.items]
    assert starts == sorted(starts)


async def test_budget_with_extra_line_still_matches_total() -> None:
    extra = Budget(lines=[*good_budget().lines, BudgetLine(category="Decor", amount=5_000)])
    llm = FakeLLM(good_script(budget=[extra]))

    result = await orchestrator(llm, max_revisions=0).run(make_request())

    assert sum(line.amount for line in result.plan.budget.lines) == 100_000
