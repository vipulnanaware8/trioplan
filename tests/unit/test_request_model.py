"""T01-T09: input validation for EventRequest."""

from datetime import time, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from app.models.request import EventRequest, EventType, clean_text
from tests.factories import TODAY, make_request, request_data


@pytest.mark.parametrize("event_type", list(EventType))
def test_t01_valid_request_for_every_event_type(event_type: EventType) -> None:
    request = make_request(event_type=event_type.value)

    assert request.event_type is event_type
    assert request.currency == "INR"
    assert request.start_minutes == 600
    assert request.end_minutes == 960


def test_event_type_label_is_readable() -> None:
    assert EventType.COLLEGE_FEST.label == "college fest"


def test_t02_past_date_is_rejected() -> None:
    with pytest.raises(ValidationError, match="past"):
        make_request(event_date=TODAY - timedelta(days=2))


def test_t03_date_more_than_two_years_ahead_is_rejected() -> None:
    with pytest.raises(ValidationError, match="2 years"):
        make_request(event_date=TODAY + timedelta(days=800))


@pytest.mark.parametrize("budget", [0, -1, 499, 50_000_001, "5000", 2500.5, True])
def test_t04_invalid_budget_is_rejected(budget: Any) -> None:
    with pytest.raises(ValidationError):
        make_request(budget=budget)


@pytest.mark.parametrize("guests", [0, -5, 10_001, 2.5, "50", None])
def test_t05_invalid_guest_count_is_rejected(guests: Any) -> None:
    with pytest.raises(ValidationError):
        make_request(guests=guests)


def test_t06_unknown_event_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_request(event_type="rave")


def test_t07_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        EventRequest.model_validate(request_data(is_admin=True))


def test_t08_notes_over_500_characters_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make_request(notes="x" * 501)


def test_t09_control_characters_are_removed_and_markup_kept_as_text() -> None:
    request = make_request(notes="Vegan\x00 food\x1b please\n\n<script>alert(1)</script>")

    assert request.notes == "Vegan food please <script>alert(1)</script>"


@pytest.mark.parametrize("missing", ["event_type", "event_date", "budget", "guests"])
def test_required_fields_are_enforced(missing: str) -> None:
    data = request_data()
    del data[missing]

    with pytest.raises(ValidationError):
        EventRequest.model_validate(data)


def test_whitespace_only_text_becomes_none() -> None:
    assert make_request(event_name="   ", city="\t").event_name is None


def test_unsupported_currency_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_request(currency="EUR")


def test_event_must_end_by_midnight() -> None:
    with pytest.raises(ValidationError, match="midnight"):
        make_request(start_time=time(20, 0), duration_hours=6)


def test_event_ending_exactly_at_midnight_is_allowed() -> None:
    assert make_request(start_time=time(18, 0), duration_hours=6).end_minutes == 1440


def test_request_is_immutable() -> None:
    request = make_request()

    with pytest.raises(ValidationError):
        request.budget = 1  # type: ignore[misc]


def test_clean_text_collapses_whitespace() -> None:
    assert clean_text("  a \t b\r\n c  ") == "a b c"
