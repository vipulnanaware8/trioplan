"""LLM access for the agents.

Agents depend on the small `LLMClient` protocol, not on Gemini directly. Production uses
`GeminiClient`; tests use a scripted fake. Every response is validated against a Pydantic
schema, so malformed model output can never reach the user.
"""

import asyncio
import logging
from typing import Any, Literal, Protocol

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app.config import Settings

logger = logging.getLogger(__name__)

AgentName = Literal["mastermind", "workhorse", "devils_advocate"]

# Keywords Gemini's JSON schema support does not need; Pydantic enforces them afterwards.
_UNSUPPORTED_SCHEMA_KEYS = frozenset({"pattern", "maxLength", "minLength", "title", "default"})

SAFETY_SETTINGS = [
    types.SafetySetting(
        category=category, threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
    )
    for category in (
        types.HarmCategory.HARM_CATEGORY_HARASSMENT,
        types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
        types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
        types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
    )
]


class LLMError(Exception):
    """The model could not produce a valid response (timeout, API error or bad output)."""


class LLMClient(Protocol):
    """What an agent needs from a language model."""

    async def generate[T: BaseModel](
        self, *, agent: AgentName, system: str, prompt: str, schema: type[T], temperature: float
    ) -> T:
        """Return a response parsed into `schema`, or raise `LLMError`."""
        ...


def llm_json_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """JSON schema for structured output, without keywords the model API does not need.

    Keys inside `properties` and `$defs` are field and model names, not keywords, so they are
    always kept (a field may itself be called "title").
    """

    def simplify(node: Any) -> Any:
        if isinstance(node, list):
            return [simplify(item) for item in node]
        if not isinstance(node, dict):
            return node
        cleaned: dict[str, Any] = {}
        for key, value in node.items():
            if key in ("properties", "$defs"):
                cleaned[key] = {name: simplify(sub) for name, sub in value.items()}
            elif key not in _UNSUPPORTED_SCHEMA_KEYS:
                cleaned[key] = simplify(value)
        if "const" in cleaned:
            cleaned["enum"] = [cleaned.pop("const")]
        return cleaned

    result: dict[str, Any] = simplify(schema.model_json_schema())
    return result


class GeminiClient:
    """`LLMClient` backed by the Gemini API, with a timeout and a bounded retry."""

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 20.0,
        max_retries: int = 1,
        retry_delay_seconds: float = 1.0,
        client: genai.Client | None = None,
    ) -> None:
        self._client = client or genai.Client(api_key=api_key)
        self._model = model
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._retry_delay = retry_delay_seconds

    async def generate[T: BaseModel](
        self, *, agent: AgentName, system: str, prompt: str, schema: type[T], temperature: float
    ) -> T:
        """Call Gemini with JSON output and validate the result. Prompts are never logged."""
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json",
            response_json_schema=llm_json_schema(schema),
            safety_settings=SAFETY_SETTINGS,
        )
        attempts = self._max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                response = await asyncio.wait_for(
                    self._client.aio.models.generate_content(
                        model=self._model, contents=prompt, config=config
                    ),
                    timeout=self._timeout,
                )
                return schema.model_validate_json(response.text or "")
            except (TimeoutError, errors.APIError, ValidationError) as exc:
                reason = type(exc).__name__
                logger.warning("%s failed (attempt %d/%d): %s", agent, attempt, attempts, reason)
                if attempt == attempts:
                    raise LLMError(f"{agent} failed after {attempts} attempts") from exc
                await asyncio.sleep(self._retry_delay * attempt)
        raise AssertionError("unreachable")  # pragma: no cover


def build_llm_client(settings: Settings) -> LLMClient | None:
    """Create the production client, or None when no API key is configured (offline mode)."""
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
        return None
    return GeminiClient(
        model=settings.gemini_model,
        api_key=settings.gemini_api_key.get_secret_value(),
        timeout_seconds=settings.llm_timeout_seconds,
    )
