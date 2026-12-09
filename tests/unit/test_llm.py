"""The Gemini client: schema shaping, retries, timeouts and configuration."""

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import SecretStr

from app.agents.llm import GeminiClient, LLMError, build_llm_client, llm_json_schema
from app.config import Settings
from app.models.plan import RiskReport, TaskPlan

VALID = '{"findings": []}'


class StubModels:
    """Mimics `client.aio.models`, replaying responses: text, an exception, or "SLOW"."""

    def __init__(self, responses: list[Any]) -> None:
        self._responses = responses
        self.configs: list[Any] = []

    async def generate_content(self, *, model: str, contents: str, config: Any) -> Any:
        self.configs.append(config)
        response = self._responses.pop(0)
        if response == "SLOW":
            await asyncio.sleep(1)
        if isinstance(response, Exception):
            raise response
        return SimpleNamespace(text=response)


def client_with(responses: list[Any], **kwargs: Any) -> tuple[GeminiClient, StubModels]:
    models = StubModels(responses)
    stub = cast(Any, SimpleNamespace(aio=SimpleNamespace(models=models)))
    options: dict[str, Any] = {"retry_delay_seconds": 0, **kwargs}
    return GeminiClient(model="test-model", client=stub, **options), models


async def ask(client: GeminiClient) -> RiskReport:
    return await client.generate(
        agent="devils_advocate", system="sys", prompt="p", schema=RiskReport, temperature=0.1
    )


async def test_valid_json_is_parsed_into_the_schema() -> None:
    client, models = client_with([VALID])

    assert await ask(client) == RiskReport()
    config = models.configs[0]
    assert config.response_mime_type == "application/json"
    assert config.temperature == 0.1
    assert len(config.safety_settings) == 4


async def test_invalid_output_is_retried_then_succeeds() -> None:
    client, models = client_with(["not json", VALID])

    assert await ask(client) == RiskReport()
    assert len(models.configs) == 2


async def test_repeated_invalid_output_raises_llm_error() -> None:
    client, _ = client_with(['{"findings": "nope"}', ""])

    with pytest.raises(LLMError, match="2 attempts"):
        await ask(client)


async def test_timeout_raises_llm_error() -> None:
    client, _ = client_with(["SLOW"], timeout_seconds=0.01, max_retries=0)

    with pytest.raises(LLMError):
        await ask(client)


def test_schema_drops_unsupported_keywords_and_converts_const() -> None:
    schema = llm_json_schema(TaskPlan)
    text = str(schema)

    assert "pattern" not in text
    assert "maxLength" not in text
    assert "const" not in text
    assert "'title': 'TaskPlan'" not in text
    step = schema["$defs"]["TaskStep"]
    assert "title" not in step  # the model-name keyword is dropped...
    assert step["properties"]["title"] == {"type": "string"}  # ...but the field is kept
    assert set(step["required"]) <= set(step["properties"])
    assert step["properties"]["assigned_to"]["enum"] == ["workhorse"]
    assert set(step["properties"]["deliverable"]["enum"]) == {"schedule", "budget", "checklist"}


def test_no_api_key_means_offline_mode() -> None:
    assert build_llm_client(Settings(_env_file=None)) is None
    assert build_llm_client(Settings(_env_file=None, gemini_api_key=SecretStr(""))) is None


def test_api_key_builds_a_gemini_client() -> None:
    settings = Settings(_env_file=None, gemini_api_key=SecretStr("test-key"))

    assert isinstance(build_llm_client(settings), GeminiClient)
