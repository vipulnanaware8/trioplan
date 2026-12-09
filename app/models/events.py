"""Progress events streamed to the browser while the agents work."""

from typing import Any, Literal

from pydantic import BaseModel, Field

EventKind = Literal["agent_start", "agent_output", "review", "revision", "final", "error"]
Actor = Literal["mastermind", "workhorse", "devils_advocate", "system"]


class AgentEvent(BaseModel):
    """One step of agent activity. `message` is plain language for the timeline."""

    kind: EventKind
    agent: Actor
    message: str
    data: dict[str, Any] = Field(default_factory=dict)
