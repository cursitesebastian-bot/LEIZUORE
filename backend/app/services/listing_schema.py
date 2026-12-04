"""Category, subtype, attribute and filter schema (GET /meta/listing-schema).

Both the adaptive publish form and the public filter drawers render from this payload,
and listing writes validate `attributes` against the exact same field definitions.
"""

from __future__ import annotations

from typing import Any

from app.errors import AppError

LANGUAGE_OPTIONS = [
    {"value": "Nepali", "label": "Nepali"},
    {"value": "English", "label": "English"},
    {"value": "Hindi", "label": "Hindi"},
    {"value": "Newari", "label": "Newari"},
    {"value": "Bilingual", "label": "Nepali & English"},
    {"value": "Instrumental", "label": "Instrumental / No dialogue"},
]

SETTING_OPTIONS = [
    {"value": "indoor", "label": "Indoor"},
    {"value": "outdoor", "label": "Outdoor"},
]

LEVEL_OPTIONS = [
    {"value": "beginner", "label": "Beginner friendly"},
    {"value": "intermediate", "label": "Intermediate"},
    {"value": "advanced", "label": "Advanced"},
    {"value": "all", "label": "All levels"},
]

DIFFICULTY_OPTIONS = [
    {"value": "easy", "label": "Easy"},
    {"value": "medium", "label": "Medium"},
    {"value": "hard", "label": "Hard"},
]

DEVICE_OPTIONS = [
    {"value": "PS5", "label": "PS5"},
    {"value": "PC", "label": "Gaming PC"},
    {"value": "VR", "label": "VR Headset"},
    {"value": "Switch", "label": "Nintendo Switch"},
    {"value": "Racing Sim", "label": "Racing Sim"},
]

CUISINE_OPTIONS = [
    {"value": "Newari", "label": "Newari"},
    {"value": "Nepali", "label": "Nepali"},
    {"value": "Momos & Tibetan", "label": "Momos & Tibetan"},
    {"value": "Cafe & Bakery", "label": "Cafe & Bakery"},
    {"value": "Asian", "label": "Asian"},
    {"value": "Continental", "label": "Continental"},
    {"value": "Indian", "label": "Indian"},
    {"value": "Bar & Grill", "label": "Bar & Grill"},
]

DINING_STYLE_OPTIONS = [
    {"value": "Family dining", "label": "Family dining"},
    {"value": "Pub & bar", "label": "Pub & bar"},
    {"value": "Fine dining", "label": "Fine dining"},
    {"value": "Rooftop", "label": "Rooftop"},
    {"value": "Outdoor seating", "label": "Outdoor seating"},
    {"value": "Live music", "label": "Live music"},
]

VIDEO_FIELD = {"key": "video_url", "label": "Poster video link (mp4, optional)", "type": "text", "required": False}

DINING_FIELDS = [VIDEO_FIELD,
    {"key": "dining_style", "label": "Dining style", "type": "multiselect", "required": False, "options": DINING_STYLE_OPTIONS},
    {"key": "seats", "label": "Seating capacity", "type": "number", "min": 1, "max": 5000, "unit": "seats", "required": False},
]

PRICE_RANGE_OPTIONS = [
    {"value": "1", "label": "Rs · Budget"},
    {"value": "2", "label": "Rs Rs · Moderate"},
    {"value": "3", "label": "Rs Rs Rs · Upscale"},
    {"value": "4", "label": "Rs Rs Rs Rs · Fine dining"},
]

GENRE_OPTIONS = [
    {"value": "Rock", "label": "Rock"},
    {"value": "Indie", "label": "Indie"},
    {"value": "Acoustic", "label": "Acoustic"},
    {"value": "Electronic", "label": "Electronic"},
    {"value": "Folk", "label": "Folk"},
    {"value": "Hip Hop", "label": "Hip Hop"},
    {"value": "Stand-up", "label": "Stand-up Comedy"},
    {"value": "Drama", "label": "Drama / Theatre"},
    {"value": "Documentary", "label": "Documentary / Film"},
    {"value": "Other", "label": "Other"},
]


def _f_duration(required: bool = False) -> dict:
    return {"key": "duration_minutes", "label": "Session duration", "type": "number", "min": 10, "max": 1440, "unit": "min", "required": required}


def _f_group(req_min: bool = False, req_max: bool = False) -> list[dict]:
    return [
        {"key": "group_min", "label": "Minimum group size", "type": "number", "min": 1, "max": 50, "unit": "people", "required": req_min},
        {"key": "group_max", "label": "Maximum group size", "type": "number", "min": 1, "max": 100, "unit": "people", "required": req_max},
    ]


CATEGORIES_SPEC: list[dict[str, Any]] = [
    {
        "id": "events",
        "label": "Events",
        "subtypes": [
            {
                "id": "festival",
                "label": "Festival",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                    {"key": "lineup", "label": "Featured guests or acts", "type": "lineup", "required": False},
                ],
            },
            {
                "id": "meetup",
                "label": "Meetup",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                ],
            },
            {
                "id": "market",
                "label": "Market & Pop-up",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "offers", "label": "Highlights & stalls", "type": "list", "required": False},
                ],
            },
            {
                "id": "workshop",
                "label": "Workshop",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "level", "label": "Level", "type": "select", "required": False, "options": LEVEL_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                    {"key": "materials_included", "label": "Materials provided", "type": "bool", "required": False},
                ],
            },
            {
                "id": "community",
                "label": "Community",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                ],
            },
        ],
    },
    {
        "id": "activities",
        "label": "Activities",
        "subtypes": [
            {
                "id": "escape_room",
                "label": "Escape rooms",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "group",
                "fields": [
                    {"key": "difficulty", "label": "Difficulty", "type": "select", "required": True, "options": DIFFICULTY_OPTIONS},
                    *_f_group(req_min=True, req_max=True),
                    _f_duration(required=True),
                ],
            },
            {
                "id": "gaming",
                "label": "Gaming & Arcades",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "devices", "label": "Consoles & gear", "type": "multiselect", "required": True, "options": DEVICE_OPTIONS},
                    {"key": "hourly_rate", "label": "Hourly rate (NPR)", "type": "number", "min": 0, "max": 50000, "unit": "NPR", "required": False},
                    _f_duration(required=False),
                ],
            },
            {
                "id": "bowling_sports",
                "label": "Bowling & Indoor Sports",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "group",
                "fields": [
                    *_f_group(),
                    _f_duration(required=False),
                    {"key": "equipment_included", "label": "Gear & shoes included", "type": "bool", "required": False},
                ],
            },
            {
                "id": "adventure",
                "label": "Adventure & Outdoors",
                "kinds": ["always_on", "one_time"],
                "default_kind": "always_on",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "difficulty", "label": "Difficulty", "type": "select", "required": False, "options": DIFFICULTY_OPTIONS},
                    _f_duration(required=False),
                    *_f_group(),
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                ],
            },
            {
                "id": "kids_play",
                "label": "Kids Play",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "age_range", "label": "Recommended ages", "type": "text", "required": False},
                    _f_duration(required=False),
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                ],
            },
            {
                "id": "workshop_class",
                "label": "Workshops & Classes",
                "kinds": ["always_on", "one_time"],
                "default_kind": "always_on",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "level", "label": "Level", "type": "select", "required": False, "options": LEVEL_OPTIONS},
                    _f_duration(required=False),
                    {"key": "materials_included", "label": "Materials included", "type": "bool", "required": False},
                ],
            },
            {
                "id": "vr",
                "label": "VR Experiences",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "devices", "label": "VR systems", "type": "multiselect", "required": False, "options": DEVICE_OPTIONS},
                    {"key": "hourly_rate", "label": "Hourly rate (NPR)", "type": "number", "min": 0, "max": 50000, "unit": "NPR", "required": False},
                    _f_duration(required=False),
                    *_f_group(),
                ],
            },
            {
                "id": "karting",
                "label": "Karting & Tracks",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "standard",
                "fields": [
                    _f_duration(required=False),
                    {"key": "min_height_cm", "label": "Minimum height", "type": "number", "min": 80, "max": 220, "unit": "cm", "required": False},
                    {"key": "equipment_included", "label": "Helmet & gear included", "type": "bool", "required": False},
                ],
            },
        ],
    },
    {
        "id": "fitness",
        "label": "Fitness",
        "subtypes": [
            {
                "id": "run_club",
                "label": "Run Clubs",
                "kinds": ["one_time", "always_on"],
                "default_kind": "one_time",
                "ticket_hint": "drop_in",
                "fields": [
                    {"key": "level", "label": "Pace / level", "type": "select", "required": False, "options": LEVEL_OPTIONS},
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "access", "label": "Access type", "type": "select", "required": False, "options": [{"value": "drop_in", "label": "Drop-in"}, {"value": "membership", "label": "Membership"}]},
                    {"key": "distance_label", "label": "Run distance", "type": "text", "required": False},
                    {"key": "what_to_bring", "label": "What to bring", "type": "list", "required": False},
                ],
            },
            {
                "id": "gym_studio",
                "label": "Gyms & Studios",
                "kinds": ["always_on", "one_time"],
                "default_kind": "always_on",
                "ticket_hint": "drop_in",
                "fields": [
                    {"key": "level", "label": "Level", "type": "select", "required": False, "options": LEVEL_OPTIONS},
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "access", "label": "Access type", "type": "select", "required": False, "options": [{"value": "drop_in", "label": "Drop-in"}, {"value": "membership", "label": "Membership"}]},
                    {"key": "instructor", "label": "Coach / instructor", "type": "text", "required": False},
                    {"key": "what_to_bring", "label": "What to bring", "type": "list", "required": False},
                ],
            },
            {
                "id": "yoga",
                "label": "Yoga & Mindfulness",
                "kinds": ["always_on", "one_time"],
                "default_kind": "always_on",
                "ticket_hint": "drop_in",
                "fields": [
                    {"key": "level", "label": "Level", "type": "select", "required": False, "options": LEVEL_OPTIONS},
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "access", "label": "Access type", "type": "select", "required": False, "options": [{"value": "drop_in", "label": "Drop-in"}, {"value": "membership", "label": "Membership"}]},
                    {"key": "instructor", "label": "Instructor", "type": "text", "required": False},
                    {"key": "what_to_bring", "label": "What to bring", "type": "list", "required": False},
                ],
            },
            {
                "id": "climbing",
                "label": "Climbing",
                "kinds": ["always_on", "one_time"],
                "default_kind": "always_on",
                "ticket_hint": "drop_in",
                "fields": [
                    {"key": "level", "label": "Level", "type": "select", "required": False, "options": LEVEL_OPTIONS},
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "access", "label": "Access type", "type": "select", "required": False, "options": [{"value": "drop_in", "label": "Drop-in"}, {"value": "membership", "label": "Membership"}]},
                    {"key": "what_to_bring", "label": "What to bring", "type": "list", "required": False},
                ],
            },
            {
                "id": "team_sports",
                "label": "Team Sports",
                "kinds": ["one_time", "always_on"],
                "default_kind": "one_time",
                "ticket_hint": "drop_in",
                "fields": [
                    {"key": "level", "label": "Level", "type": "select", "required": False, "options": LEVEL_OPTIONS},
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "access", "label": "Access type", "type": "select", "required": False, "options": [{"value": "drop_in", "label": "Drop-in"}, {"value": "membership", "label": "Membership"}]},
                    {"key": "what_to_bring", "label": "What to bring", "type": "list", "required": False},
                ],
            },
            {
                "id": "class",
                "label": "Group Classes",
                "kinds": ["always_on", "one_time"],
                "default_kind": "always_on",
                "ticket_hint": "drop_in",
                "fields": [
                    {"key": "level", "label": "Level", "type": "select", "required": False, "options": LEVEL_OPTIONS},
                    {"key": "setting", "label": "Setting", "type": "select", "required": False, "options": SETTING_OPTIONS},
                    {"key": "access", "label": "Access type", "type": "select", "required": False, "options": [{"value": "drop_in", "label": "Drop-in"}, {"value": "membership", "label": "Membership"}]},
                    {"key": "instructor", "label": "Instructor", "type": "text", "required": False},
                    {"key": "what_to_bring", "label": "What to bring", "type": "list", "required": False},
                ],
            },
        ],
    },
    {
        "id": "shows",
        "label": "Shows",
        "subtypes": [
            {
                "id": "music",
                "label": "Live Music",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "genre", "label": "Genre", "type": "select", "required": False, "options": GENRE_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                    {"key": "doors_open", "label": "Doors open", "type": "time", "required": False},
                    VIDEO_FIELD,
                    {"key": "lineup", "label": "Lineup", "type": "lineup", "required": False},
                ],
            },
            {
                "id": "comedy",
                "label": "Comedy",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "genre", "label": "Style", "type": "select", "required": False, "options": GENRE_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                    {"key": "doors_open", "label": "Doors open", "type": "time", "required": False},
                    VIDEO_FIELD,
                    {"key": "lineup", "label": "Comedians", "type": "lineup", "required": False},
                ],
            },
            {
                "id": "theatre",
                "label": "Theatre",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "genre", "label": "Genre", "type": "select", "required": False, "options": GENRE_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                    {"key": "doors_open", "label": "Doors open", "type": "time", "required": False},
                    VIDEO_FIELD,
                    {"key": "lineup", "label": "Cast & director", "type": "lineup", "required": False},
                ],
            },
            {
                "id": "film",
                "label": "Film Screening",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "genre", "label": "Genre", "type": "select", "required": False, "options": GENRE_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                    {"key": "doors_open", "label": "Doors open", "type": "time", "required": False},
                    VIDEO_FIELD,
                    _f_duration(required=False),
                ],
            },
            {
                "id": "festival",
                "label": "Performance Festival",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "genre", "label": "Genre", "type": "select", "required": False, "options": GENRE_OPTIONS},
                    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
                    {"key": "doors_open", "label": "Doors open", "type": "time", "required": False},
                    VIDEO_FIELD,
                    {"key": "lineup", "label": "Lineup", "type": "lineup", "required": False},
                ],
            },
        ],
    },
    {
        "id": "bites",
        "label": "Bites",
        "subtypes": [
            {
                "id": "restaurant",
                "label": "Restaurant",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "table",
                "fields": [
                    {"key": "cuisines", "label": "Cuisines", "type": "multiselect", "required": True, "options": CUISINE_OPTIONS},
                    {"key": "price_range", "label": "Price range", "type": "select", "required": True, "options": PRICE_RANGE_OPTIONS},
                    {"key": "offers", "label": "Offers & specials", "type": "list", "required": False},
                    *DINING_FIELDS,
                    {"key": "menu_images", "label": "Menu photos", "type": "images", "required": False},
                ],
            },
            {
                "id": "cafe",
                "label": "Cafe & Bakery",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "table",
                "fields": [
                    {"key": "cuisines", "label": "Style & menu", "type": "multiselect", "required": True, "options": CUISINE_OPTIONS},
                    {"key": "price_range", "label": "Price range", "type": "select", "required": True, "options": PRICE_RANGE_OPTIONS},
                    {"key": "offers", "label": "Offers & specials", "type": "list", "required": False},
                    *DINING_FIELDS,
                    {"key": "menu_images", "label": "Menu photos", "type": "images", "required": False},
                ],
            },
            {
                "id": "bar",
                "label": "Bar & Lounge",
                "kinds": ["always_on"],
                "default_kind": "always_on",
                "ticket_hint": "table",
                "fields": [
                    {"key": "cuisines", "label": "Food & drinks", "type": "multiselect", "required": False, "options": CUISINE_OPTIONS},
                    {"key": "price_range", "label": "Price range", "type": "select", "required": True, "options": PRICE_RANGE_OPTIONS},
                    {"key": "offers", "label": "Happy hours & offers", "type": "list", "required": False},
                    *DINING_FIELDS,
                    {"key": "menu_images", "label": "Menu photos", "type": "images", "required": False},
                ],
            },
            {
                "id": "food_festival",
                "label": "Food Festival & Tasting",
                "kinds": ["one_time"],
                "default_kind": "one_time",
                "ticket_hint": "standard",
                "fields": [
                    {"key": "cuisines", "label": "Cuisines", "type": "multiselect", "required": False, "options": CUISINE_OPTIONS},
                    {"key": "price_range", "label": "Price range", "type": "select", "required": False, "options": PRICE_RANGE_OPTIONS},
                    {"key": "offers", "label": "Featured tastings", "type": "list", "required": False},
                ],
            },
        ],
    },
]

COMMON_FIELDS_SPEC: list[dict[str, Any]] = [
    {"key": "whats_included", "label": "What's included", "type": "list", "required": False},
    {"key": "rules", "label": "Rules & notes", "type": "textarea", "required": False},
    {"key": "age_min", "label": "Minimum age", "type": "number", "min": 0, "max": 99, "unit": "years", "required": False},
    {"key": "language", "label": "Language", "type": "select", "required": False, "options": LANGUAGE_OPTIONS},
]

FILTERS_SPEC: dict[str, Any] = {
    "events": [
        {"key": "free", "label": "Free", "type": "toggle"},
        {"key": "price_max", "label": "Max price (NPR)", "type": "number"},
        {"key": "subtype", "label": "Type", "type": "select", "options": [{"value": s["id"], "label": s["label"]} for s in CATEGORIES_SPEC[0]["subtypes"]]},
    ],
    "activities": {
        "_common": [
            {"key": "free", "label": "Free", "type": "toggle"},
            {"key": "max_duration", "label": "Max duration (min)", "type": "number"},
        ],
        "escape_room": [
            {"key": "difficulty", "label": "Difficulty", "type": "select", "options": DIFFICULTY_OPTIONS},
            {"key": "group_size", "label": "Group size", "type": "number"},
            {"key": "max_duration", "label": "Max duration (min)", "type": "number"},
        ],
        "gaming": [
            {"key": "devices", "label": "Consoles & gear", "type": "multiselect", "options": DEVICE_OPTIONS},
            {"key": "hourly_max", "label": "Max hourly rate (NPR)", "type": "number"},
        ],
        "adventure": [
            {"key": "difficulty", "label": "Difficulty", "type": "select", "options": DIFFICULTY_OPTIONS},
            {"key": "max_duration", "label": "Max duration (min)", "type": "number"},
            {"key": "age", "label": "Your age", "type": "number"},
        ],
        "vr": [
            {"key": "devices", "label": "VR systems", "type": "multiselect", "options": DEVICE_OPTIONS},
            {"key": "hourly_max", "label": "Max hourly rate (NPR)", "type": "number"},
        ],
    },
    "fitness": [
        {"key": "level", "label": "Level", "type": "select", "options": LEVEL_OPTIONS},
        {
            "key": "time_of_day",
            "label": "Time of day",
            "type": "select",
            "options": [
                {"value": "morning", "label": "Morning (5am-12pm)"},
                {"value": "afternoon", "label": "Afternoon (12pm-5pm)"},
                {"value": "evening", "label": "Evening (5pm-9pm)"},
                {"value": "night", "label": "Night (9pm+)"},
            ],
        },
        {"key": "setting", "label": "Setting", "type": "select", "options": SETTING_OPTIONS},
        {
            "key": "access",
            "label": "Access",
            "type": "select",
            "options": [{"value": "drop_in", "label": "Drop-in"}, {"value": "membership", "label": "Membership"}],
        },
    ],
    "shows": [
        {"key": "subtype", "label": "Type", "type": "select", "options": [{"value": s["id"], "label": s["label"]} for s in CATEGORIES_SPEC[3]["subtypes"]]},
        {"key": "language", "label": "Language", "type": "select", "options": LANGUAGE_OPTIONS},
        {"key": "genre", "label": "Genre", "type": "select", "options": GENRE_OPTIONS},
        {"key": "price_max", "label": "Max price (NPR)", "type": "number"},
    ],
    "bites": [
        {"key": "cuisine", "label": "Cuisine", "type": "multiselect", "options": CUISINE_OPTIONS},
        {"key": "price_range", "label": "Price range", "type": "multiselect", "options": PRICE_RANGE_OPTIONS},
        {"key": "open_now", "label": "Open now", "type": "toggle"},
        {"key": "table_tonight", "label": "Table tonight", "type": "toggle"},
        {"key": "has_offers", "label": "Has offers", "type": "toggle"},
    ],
}

# Fast lookup tables
CATEGORY_MAP: dict[str, dict[str, Any]] = {c["id"]: c for c in CATEGORIES_SPEC}
SUBTYPE_MAP: dict[tuple[str, str], dict[str, Any]] = {
    (c["id"], s["id"]): s for c in CATEGORIES_SPEC for s in c["subtypes"]
}


def get_listing_schema() -> dict[str, Any]:
    return {
        "categories": CATEGORIES_SPEC,
        "common_fields": COMMON_FIELDS_SPEC,
        "filters": FILTERS_SPEC,
    }


def get_subtype_spec(category: str, subtype: str | None) -> dict[str, Any] | None:
    if not subtype:
        return None
    return SUBTYPE_MAP.get((category, subtype))


def _coerce_field_value(spec: dict[str, Any], value: Any, field_path: str, errors: list[dict[str, str]]) -> Any:
    ftype = spec["type"]
    if value is None:
        return None
    if ftype in ("text", "textarea", "time"):
        if not isinstance(value, str):
            errors.append({"field": field_path, "message": f"{spec['label']} must be text."})
            return value
        return value.strip()
    if ftype == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append({"field": field_path, "message": f"{spec['label']} must be a number."})
            return value
        num = int(value) if float(value).is_integer() else float(value)
        if "min" in spec and num < spec["min"]:
            errors.append({"field": field_path, "message": f"{spec['label']} must be at least {spec['min']}."})
        if "max" in spec and num > spec["max"]:
            errors.append({"field": field_path, "message": f"{spec['label']} must be at most {spec['max']}."})
        return num
    if ftype == "bool":
        if not isinstance(value, bool):
            errors.append({"field": field_path, "message": f"{spec['label']} must be true or false."})
        return value
    if ftype == "select":
        allowed = {o["value"] for o in spec.get("options", [])}
        str_val = str(value)
        if allowed and str_val not in allowed:
            errors.append({"field": field_path, "message": f"Choose a valid option for {spec['label']}."})
        return str_val
    if ftype in ("multiselect", "list", "lineup", "images"):
        if not isinstance(value, list):
            errors.append({"field": field_path, "message": f"{spec['label']} must be a list."})
            return value
        if ftype == "multiselect":
            allowed = {o["value"] for o in spec.get("options", [])}
            cleaned = [str(v) for v in value]
            if allowed and any(v not in allowed for v in cleaned):
                errors.append({"field": field_path, "message": f"Choose valid options for {spec['label']}."})
            return cleaned
        return [str(v).strip() for v in value if str(v).strip()]
    return value


def validate_attributes(
    category: str,
    subtype: str | None,
    attributes: dict[str, Any] | None,
    *,
    require_required: bool = False,
) -> dict[str, Any]:
    """Validate listing.attributes against its subtype field specs. Raises 422 on invalid keys/values."""
    attrs = dict(attributes or {})
    if not attrs and not require_required:
        return {}

    spec = get_subtype_spec(category, subtype)
    if subtype and spec is None:
        raise AppError(
            422,
            "validation_error",
            f"'{subtype}' is not a valid type for {category}.",
            [{"field": "subtype", "message": f"Choose a valid type for {category}."}],
        )

    if spec is None:
        if attrs:
            raise AppError(
                422,
                "validation_error",
                "Pick a sub-type before setting category attributes.",
                [{"field": "subtype", "message": "Pick a sub-type first."}],
            )
        return {}

    field_map = {f["key"]: f for f in spec.get("fields", [])}
    errors: list[dict[str, str]] = []
    cleaned: dict[str, Any] = {}

    for key, val in attrs.items():
        if key not in field_map:
            errors.append({"field": f"attributes.{key}", "message": f"Unknown attribute '{key}'."})
            continue
        coerced = _coerce_field_value(field_map[key], val, f"attributes.{key}", errors)
        if coerced is not None and coerced != "" and coerced != []:
            cleaned[key] = coerced

    if "group_min" in cleaned and "group_max" in cleaned:
        if cleaned["group_max"] < cleaned["group_min"]:
            errors.append({"field": "attributes.group_max", "message": "Maximum group size must be at least the minimum."})

    if require_required:
        for field in spec.get("fields", []):
            if field.get("required"):
                val = cleaned.get(field["key"])
                if val is None or val == "" or val == []:
                    errors.append({"field": f"attributes.{field['key']}", "message": f"{field['label']} is required."})

    if errors:
        raise AppError(422, "validation_error", errors[0]["message"], errors)
    return cleaned


def extract_highlights(attributes: dict[str, Any] | None) -> dict[str, Any]:
    """Build the compact `highlights` dict on ListingCard from attributes."""
    attrs = attributes or {}
    out: dict[str, Any] = {}
    for key in ("difficulty", "cuisines", "level", "language", "genre", "offers", "dining_style", "video_url"):
        if attrs.get(key):
            out[key] = attrs[key]
    if attrs.get("seats") is not None:
        try:
            out["seats"] = int(attrs["seats"])
        except (TypeError, ValueError):
            pass
    if attrs.get("price_range") is not None:
        try:
            out["price_range"] = int(attrs["price_range"])
        except (TypeError, ValueError):
            pass
    return out
