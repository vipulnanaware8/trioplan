"""Event-planning knowledge shared by the validators, auto-repair and the fallback planner.

Keeping these thresholds and keyword lists in one place means the checker, the repairer and
the offline planner can never disagree about what a good plan looks like.
"""

import re
from dataclasses import dataclass

from app.models.request import EventRequest, EventType

MIN_CONTINGENCY_SHARE = 0.05
MAX_CATEGORY_SHARE = 0.60
WEDDING_VENUE_MAX_SHARE = 0.70
SUM_TOLERANCE = 1
SETUP_ALLOWANCE_MINUTES = 180
TEARDOWN_ALLOWANCE_MINUTES = 120
BREAK_REQUIRED_AFTER_HOURS = 3
INR_PER_USD = 85  # rough rate, used only to scale sanity thresholds for USD budgets

CONTINGENCY_KEYWORDS = ("contingency", "buffer", "reserve")
FOOD_KEYWORDS = (
    "food", "catering", "meal", "refreshment", "snack",
    "lunch", "dinner", "breakfast", "cake", "beverage",
)  # fmt: skip
BREAK_KEYWORDS = (
    "break", "lunch", "dinner", "breakfast", "meal",
    "snack", "refreshment", "interval",
)  # fmt: skip

# Minimum realistic food spend per guest in INR, by event type (0 = no minimum).
FOOD_FLOOR_INR: dict[EventType, int] = {
    EventType.COLLEGE_FEST: 100,
    EventType.WORKSHOP: 150,
    EventType.BIRTHDAY_PARTY: 250,
    EventType.WEDDING: 400,
    EventType.CONFERENCE: 300,
    EventType.MEETUP: 0,
    EventType.OTHER: 0,
}


@dataclass(frozen=True)
class Essential:
    """A checklist item every plan of a given event type must include."""

    item: str
    category: str
    keywords: tuple[str, ...]


COMMON_ESSENTIALS = (
    Essential(
        "Pack a first aid kit and share emergency contacts",
        "Safety",
        ("first aid", "first-aid", "medical"),
    ),
)
ESSENTIALS_BY_TYPE: dict[EventType, tuple[Essential, ...]] = {
    EventType.COLLEGE_FEST: (
        Essential(
            "Get written permission from college authorities",
            "Permissions",
            ("permission", "approval", "noc"),
        ),
        Essential("Arrange security and crowd management volunteers", "Safety", ("security",)),
    ),
    EventType.WORKSHOP: (
        Essential("Prepare participation certificates", "Certificates", ("certificate",)),
        Essential(
            "Test projector, microphone and sound system",
            "AV",
            ("projector", "microphone", "sound", "audio"),
        ),
    ),
    EventType.BIRTHDAY_PARTY: (Essential("Order the birthday cake", "Food", ("cake",)),),
    EventType.WEDDING: (
        Essential("Confirm catering menu and head count", "Food", ("cater",)),
        Essential("Send invitations to all guests", "Invitations", ("invitation", "invite")),
    ),
    EventType.CONFERENCE: (
        Essential("Confirm all speakers and session times", "Speakers", ("speaker",)),
        Essential("Set up the registration desk", "Registration", ("registration",)),
    ),
    EventType.MEETUP: (Essential("Book the venue", "Venue", ("venue",)),),
    EventType.OTHER: (),
}


def essentials_for(event_type: EventType) -> tuple[Essential, ...]:
    """All essentials for an event type, including those common to every event."""
    return ESSENTIALS_BY_TYPE[event_type] + COMMON_ESSENTIALS


def contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    """Case-insensitive check whether any keyword occurs in the text."""
    lowered = text.lower()
    return any(keyword in lowered for keyword in keywords)


def is_contingency(category: str) -> bool:
    """True when a budget category is a reserve for unexpected costs."""
    return contains_any(category, CONTINGENCY_KEYWORDS)


def is_food(category: str) -> bool:
    """True when a budget category pays for food or drinks."""
    return contains_any(category, FOOD_KEYWORDS)


def category_keywords(category: str) -> set[str]:
    """Significant words of a category name, used to match checklist items to budget lines."""
    words = {word for word in re.findall(r"[a-z]+", category.lower()) if len(word) >= 4}
    return words or {category.strip().lower()}


def food_floor_per_guest(request: EventRequest) -> float:
    """Minimum realistic food spend per guest in the request's currency."""
    floor = FOOD_FLOOR_INR[request.event_type]
    return floor if request.currency == "INR" else floor / INR_PER_USD
