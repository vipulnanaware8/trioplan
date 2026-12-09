"""Date and time helpers.

Dates are interpreted in India Standard Time (UTC+05:30, no daylight saving), because the
target users are in India while the server may run in another timezone.
"""

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), name="IST")
MINUTES_PER_DAY = 24 * 60
LAST_MINUTE_OF_DAY = MINUTES_PER_DAY - 1


def today_ist() -> date:
    """Return today's date in India Standard Time."""
    return datetime.now(IST).date()


def to_minutes(hhmm: str) -> int:
    """Convert a 24-hour "HH:MM" string to minutes after midnight."""
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def from_minutes(total: int) -> str:
    """Convert minutes after midnight to "HH:MM", clamped to 00:00-23:59."""
    clamped = max(0, min(total, LAST_MINUTE_OF_DAY))
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def clamp_date(value: date, earliest: date, latest: date) -> date:
    """Clamp a date into the inclusive range [earliest, latest]."""
    return max(earliest, min(value, latest))


def days_before(event_date: date, days: int, today: date) -> date:
    """A due date `days` before the event, never earlier than today or later than the event."""
    return clamp_date(event_date - timedelta(days=days), today, event_date)
