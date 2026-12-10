"""Slot-filling dialogue state machine.

Tracks which booking fields still need to be collected and drives the
conversation one slot at a time.  State lives in ChatSession.state (JSON).
"""

from __future__ import annotations

SLOT_ORDER: list[str] = [
    "package",
    "date",
    "start_time",
    "end_time",
    "guest_count",
    "name",
    "email",
    "phone",
]

SLOT_PROMPTS: dict[str, str] = {
    "package": "Which package would you like? (e.g. Acoustic Set, Wedding Package, Major Concert Setup)",
    "date": "What date is your event? (e.g. 'next Friday', 'Oct 25', '2026-10-25')",
    "start_time": "What time should it start? (e.g. '6pm', '18:00')",
    "end_time": "And what time does it end? (e.g. '10pm', '22:00')",
    "guest_count": "Approximately how many guests?",
    "name": "Your full name, please?",
    "email": "Your email address?",
    "phone": "Your phone number?",
    "venue": "And the venue name and address?",
}

DEFAULT_DURATION_HOURS = 6.0


def fresh_state() -> dict:
    return {"slot_index": 0, "slots": {}, "confirmed": False, "booking_reference": None}


def next_missing_slot(state: dict) -> str | None:
    slots = state.get("slots", {})
    index = state.get("slot_index", 0)
    order = SLOT_ORDER[index:]
    for slot in order:
        if slot not in slots or slots[slot] in (None, ""):
            return slot
    return None


def apply_entities(state: dict, entities: dict) -> dict:
    slots = dict(state.get("slots", {}))
    if "date" in entities:
        slots["date"] = entities["date"]
    if "start_time" in entities:
        slots["start_time"] = entities["start_time"]
    if "end_time" in entities:
        slots["end_time"] = entities["end_time"]
    if "guests" in entities:
        slots["guest_count"] = entities["guests"]
    if "email" in entities:
        slots["email"] = entities["email"]
    if "phone" in entities:
        slots["phone"] = entities["phone"]
    if "name" in entities:
        slots["name"] = entities["name"]
    if "promo_code" in entities:
        slots["promo_code"] = entities["promo_code"]
    state["slots"] = slots
    return state
