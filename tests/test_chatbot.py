"""Chatbot: intent classification, entity extraction, and end-to-end booking."""

from __future__ import annotations

from helpers import FUTURE_ISO

from app.services.chat.dialog import apply_entities, fresh_state, next_missing_slot
from app.services.chat.engine import ChatEngine
from app.services.chat.entities import (
    extract_entities,
    parse_date,
    parse_guests,
    parse_time,
)
from app.services.chat.router import classify


def test_date_parsing():
    assert parse_date("tomorrow") is not None
    assert parse_date("2026-12-25").isoformat() == "2026-12-25"
    assert parse_date("12/25") is not None
    assert parse_date("next friday") is not None


def test_time_parsing():
    assert parse_time("8pm") == __import__("datetime", fromlist=["time"]).time(20, 0)
    assert parse_time("18:00") == __import__("datetime", fromlist=["time"]).time(18, 0)
    assert parse_time("noon") == __import__("datetime", fromlist=["time"]).time(12, 0)


def test_guest_parsing():
    assert parse_guests("150 guests") == 150
    assert parse_guests("for 120 people") == 120


def test_email_phone_extraction():
    e = extract_entities("reach me at alice@example.com or 555-014-2200", "start_booking")
    assert e.get("email") == "alice@example.com"
    assert e.get("phone") == "555-014-2200"


def test_intent_classification():
    intent, conf = classify("I want to book the wedding package")
    assert intent in (
        "start_booking",
        "check_availability",
        "faq.packages",
        "faq.package_detail",
    )
    intent, conf = classify("how much does it cost")
    assert intent == "faq.pricing"
    intent, conf = classify("thank you")
    assert intent == "thanks"


def test_slot_filling_state():
    state = fresh_state()
    state = apply_entities(state, {"date": "2026-12-25", "guests": 100})
    assert state["slots"]["date"] == "2026-12-25"
    assert state["slots"]["guest_count"] == 100
    assert next_missing_slot(state) == "package"  # first slot


def test_end_to_end_chat_booking(client):
    from app.core.database import session_scope

    with session_scope() as session:
        eng = ChatEngine(session)
        s = eng.create_session(customer_email="alice@example.com")
        # Turn 1: package, date, time, guests, email, phone
        reply = eng.handle(
            s.session_key,
            f"I want to book the acoustic set on {FUTURE_ISO} from 6pm to 10pm for 50 guests. "
            "Email alice@example.com, phone 555-014-2200.",
        )
        assert reply.booking is None
        # Turn 2: venue + name
        reply = eng.handle(s.session_key, "The venue is Town Hall and my name is Alice Smith.")
        assert reply.booking is None
        # Turn 3: confirm
        reply = eng.handle(s.session_key, "yes, confirm it")
        assert reply.booking is not None, reply.reply
        assert reply.booking["reference"].startswith("FDP-")
        assert reply.intent == "booking.confirm"
