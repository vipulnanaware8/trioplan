"""A scripted stand-in for Gemini, so agent tests are fast, offline and deterministic."""

from collections.abc import Sequence

from pydantic import BaseModel

from app.agents.llm import AgentName, LLMError
from app.agents.mastermind import default_task_plan
from app.models.plan import RiskReport
from tests.factories import good_budget, good_checklist, good_schedule, make_request

Response = BaseModel | Exception


class FakeLLM:
    """Returns queued responses per key and records every call.

    Keys are "mastermind", "devils_advocate", or the deliverable name ("schedule", "budget",
    "checklist") for Workhorse calls. The last queued response repeats when the queue runs out.
    """

    def __init__(self, script: dict[str, Sequence[Response]]) -> None:
        self._script = {key: list(responses) for key, responses in script.items()}
        self.calls: list[str] = []
        self.prompts: list[tuple[str, str]] = []

    async def generate[T: BaseModel](
        self, *, agent: AgentName, system: str, prompt: str, schema: type[T], temperature: float
    ) -> T:
        key = schema.__name__.lower() if agent == "workhorse" else agent
        self.calls.append(key)
        self.prompts.append((key, prompt))
        queue = self._script.get(key)
        if not queue:
            raise LLMError(f"no scripted response for {key}")
        response = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(response, Exception):
            raise response
        if not isinstance(response, schema):
            raise TypeError(f"scripted {type(response).__name__} for {key}, expected {schema}")
        return response


def good_script(**overrides: Sequence[Response]) -> dict[str, Sequence[Response]]:
    """A script where every agent succeeds first time; override keys to inject problems."""
    script: dict[str, Sequence[Response]] = {
        "mastermind": [default_task_plan(make_request())],
        "schedule": [good_schedule()],
        "budget": [good_budget()],
        "checklist": [good_checklist()],
        "devils_advocate": [RiskReport()],
    }
    script.update(overrides)
    return script
