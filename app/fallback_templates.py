"""Template data for the offline planner: budget splits and run-sheets per event type."""

from app.models.request import EventType

# (category, percent of total, rationale). Each sums to 90%; the rest is contingency.
BUDGET_TEMPLATES: dict[EventType, tuple[tuple[str, int, str], ...]] = {
    EventType.COLLEGE_FEST: (
        ("Venue & Stage", 15, "Stage, seating and venue charges."),
        ("Sound & Lights", 15, "PA system, lights and a technician."),
        ("Food & Refreshments", 35, "Food stalls or meals for guests and volunteers."),
        ("Prizes & Certificates", 10, "Competition prizes and certificates."),
        ("Security & Safety", 5, "Security staff, first aid and fire safety."),
        ("Decor", 5, "Banners, backdrops and signage."),
        ("Marketing & Printing", 5, "Posters, social media and passes."),
    ),
    EventType.WORKSHOP: (
        ("Venue", 20, "Hall or classroom with seating."),
        ("Food & Refreshments", 35, "Tea, snacks and lunch."),
        ("Speaker Honorarium", 15, "Fees and travel for speakers."),
        ("Printing & Certificates", 10, "Handouts, name tags and certificates."),
        ("AV Equipment", 10, "Projector, microphones and sound."),
    ),
    EventType.BIRTHDAY_PARTY: (
        ("Venue", 15, "Party hall or home setup."),
        ("Food & Cake", 40, "Meal, snacks and the birthday cake."),
        ("Decorations", 15, "Balloons, theme decor and lighting."),
        ("Entertainment & Games", 10, "Games, music or an entertainer."),
        ("Return Gifts", 10, "Small gifts for guests."),
    ),
    EventType.WEDDING: (
        ("Venue", 25, "Banquet hall or lawn."),
        ("Food & Catering", 40, "Meals for all guests."),
        ("Decor & Flowers", 10, "Mandap, stage and floral decor."),
        ("Photography", 10, "Photographer and videographer."),
        ("Attire & Makeup", 5, "Outfits and makeup artist."),
    ),
    EventType.CONFERENCE: (
        ("Venue", 25, "Auditorium and breakout rooms."),
        ("Food & Refreshments", 35, "Lunch, tea and snacks."),
        ("Speakers & Travel", 15, "Speaker fees, travel and stay."),
        ("AV Equipment", 10, "Projectors, microphones and streaming."),
        ("Marketing & Badges", 5, "Promotion, badges and signage."),
    ),
    EventType.MEETUP: (
        ("Venue", 35, "Meeting space with seating."),
        ("Food & Snacks", 35, "Snacks and drinks."),
        ("Marketing", 10, "Event page and promotion."),
        ("Supplies", 10, "Name tags, stationery and extension cords."),
    ),
    EventType.OTHER: (
        ("Venue", 30, "Space suitable for the guest count."),
        ("Food & Refreshments", 35, "Meals or snacks for guests."),
        ("Logistics", 15, "Transport, rentals and setup."),
        ("Decor", 10, "Basic decoration and signage."),
    ),
}

# (activity, relative length) for the main event window.
SCHEDULE_TEMPLATES: dict[EventType, tuple[tuple[str, int], ...]] = {
    EventType.COLLEGE_FEST: (
        ("Inauguration ceremony", 1),
        ("Competitions and events", 3),
        ("Lunch break", 1),
        ("Cultural performances", 3),
        ("Prize distribution and closing", 1),
    ),
    EventType.WORKSHOP: (
        ("Registration and welcome", 1),
        ("Session 1: concepts", 3),
        ("Tea and refreshment break", 1),
        ("Session 2: hands-on practice", 3),
        ("Q&A and certificates", 1),
    ),
    EventType.BIRTHDAY_PARTY: (
        ("Guest arrival and welcome drinks", 1),
        ("Games and activities", 2),
        ("Cake cutting", 1),
        ("Meal and celebrations", 2),
        ("Return gifts and goodbyes", 1),
    ),
    EventType.WEDDING: (
        ("Guest arrival and welcome", 1),
        ("Ceremony", 3),
        ("Meal and reception", 3),
        ("Photos and send-off", 1),
    ),
    EventType.CONFERENCE: (
        ("Registration", 1),
        ("Keynote", 2),
        ("Morning sessions", 3),
        ("Lunch break", 1),
        ("Panel discussion", 2),
        ("Closing remarks", 1),
    ),
    EventType.MEETUP: (
        ("Check-in and networking", 1),
        ("Talks", 3),
        ("Refreshment break", 1),
        ("Open discussion", 2),
        ("Wrap-up", 1),
    ),
    EventType.OTHER: (
        ("Guest arrival", 1),
        ("Main programme, part 1", 3),
        ("Refreshment break", 1),
        ("Main programme, part 2", 3),
        ("Closing", 1),
    ),
}
