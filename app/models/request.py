"""Validated user input for a plan request.

Every field has a type, range or length limit, unknown fields are rejected, and free text is
cleaned of control characters. Invalid input never reaches the agents.
"""

import re
from datetime import date, time, timedelta
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.clock import MINUTES_PER_DAY, today_ist

MAX_DAYS_AHEAD = 730
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class EventType(StrEnum):
    """Supported kinds of event."""

    COLLEGE_FEST = "college_fest"
    WORKSHOP = "workshop"
    BIRTHDAY_PARTY = "birthday_party"
    WEDDING = "wedding"
    CONFERENCE = "conference"
    MEETUP = "meetup"
    OTHER = "other"

    @property
    def label(self) -> str:
        """Human-readable name, for example "college fest"."""
        return self.value.replace("_", " ")


def clean_text(value: str) -> str:
    """Replace control characters with spaces and collapse repeated whitespace."""
    return " ".join(_CONTROL_CHARS.sub(" ", value).split())


class EventRequest(BaseModel):
    """The event details a user submits: type, date, budget and guests, plus optional extras."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    event_type: EventType
    event_date: date
    budget: int = Field(strict=True, ge=500, le=50_000_000)
    guests: int = Field(strict=True, ge=1, le=10_000)
    currency: Literal["INR", "USD"] = "INR"
    event_name: str | None = Field(default=None, max_length=80)
    city: str | None = Field(default=None, max_length=60)
    start_time: time = time(10, 0)
    duration_hours: int = Field(default=6, strict=True, ge=1, le=16)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("event_date")
    @classmethod
    def _date_in_planning_window(cls, value: date) -> date:
        today = today_ist()
        if value < today:
            raise ValueError("Event date cannot be in the past.")
        if value > today + timedelta(days=MAX_DAYS_AHEAD):
            raise ValueError("Event date must be within the next 2 years.")
        return value

    @field_validator("event_name", "city", "notes")
    @classmethod
    def _clean_free_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_text(value) or None

    @model_validator(mode="after")
    def _ends_by_midnight(self) -> Self:
        if self.end_minutes > MINUTES_PER_DAY:
            raise ValueError(
                "The event must end by midnight. Choose an earlier start time or fewer hours."
            )
        return self

    @property
    def start_minutes(self) -> int:
        """Event start as minutes after midnight."""
        return self.start_time.hour * 60 + self.start_time.minute

    @property
    def end_minutes(self) -> int:
        """Event end as minutes after midnight (may equal 1440 for an event ending at midnight)."""
        return self.start_minutes + self.duration_hours * 60
