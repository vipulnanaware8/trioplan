"""Mastermind: task plan normalisation and execution ordering."""

from app.agents.mastermind import (
    Mastermind,
    default_task_plan,
    execution_waves,
    normalize_task_plan,
)
from app.models.plan import TaskPlan, TaskStep
from tests.factories import TODAY, make_request
from tests.fakes import FakeLLM


def step(step_id: str, deliverable: str, depends_on: list[str] | None = None) -> TaskStep:
    return TaskStep.model_validate(
        {
            "id": step_id,
            "title": f"Step {step_id}",
            "deliverable": deliverable,
            "instructions": "Do it well.",
            "depends_on": depends_on or [],
        }
    )


def test_default_plan_covers_all_deliverables_and_orders_checklist_last() -> None:
    plan = default_task_plan(make_request())

    assert execution_waves(plan) == [["schedule", "budget"], ["checklist"]]


def test_missing_deliverables_are_added() -> None:
    plan = TaskPlan(steps=[step("s1", "budget")])

    normalized = normalize_task_plan(plan, make_request())

    assert [s.deliverable for s in normalized.steps] == ["budget", "schedule", "checklist"]


def test_duplicate_ids_and_dangling_dependencies_are_removed() -> None:
    plan = TaskPlan(
        steps=[
            step("a", "schedule", ["ghost", "a"]),
            step("a", "budget"),
            step("b", "budget", ["a"]),
            step("c", "checklist", ["b"]),
        ]
    )

    normalized = normalize_task_plan(plan, make_request())

    assert [s.id for s in normalized.steps] == ["a", "b", "c"]
    assert normalized.steps[0].depends_on == []
    assert normalized.steps[2].depends_on == ["b"]


def test_plan_never_exceeds_eight_steps() -> None:
    plan = TaskPlan(steps=[step(f"s{n}", "schedule") for n in range(8)])

    normalized = normalize_task_plan(plan, make_request())

    assert len(normalized.steps) == 8
    assert {s.deliverable for s in normalized.steps} == {"schedule", "budget", "checklist"}


def test_independent_deliverables_run_in_one_wave() -> None:
    plan = TaskPlan(steps=[step("x", "schedule"), step("y", "budget"), step("z", "checklist")])

    assert execution_waves(plan) == [["schedule", "budget", "checklist"]]


def test_dependency_cycle_is_broken_safely() -> None:
    plan = TaskPlan(
        steps=[
            step("x", "schedule", ["y"]),
            step("y", "budget", ["x"]),
            step("z", "checklist"),
        ]
    )

    assert execution_waves(plan) == [["checklist"], ["schedule", "budget"]]


async def test_mastermind_plan_is_normalized() -> None:
    llm = FakeLLM({"mastermind": [TaskPlan(steps=[step("only", "schedule")])]})

    plan = await Mastermind(llm).plan(make_request(), TODAY)

    assert len(plan.steps) == 3
    assert llm.calls == ["mastermind"]
