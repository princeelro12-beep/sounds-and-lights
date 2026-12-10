"""Per-intent chatbot handlers.

Uniform signature: ``(db, state, message, entities, packages, intent=None)``.
All writes go through the same booking/availability services the REST API uses.
"""

from __future__ import annotations

from datetime import date, time

from app.core.errors import ConflictError, ValidationError
from app.core.time_utils import resolve_window
from app.models.enums import BookingEventType, BookingSource, BookingStatus
from app.services.availability_service import check_availability
from app.services.booking_service import create_booking, transition_status
from app.services.catalog_service import get_package
from app.services.chat.dialog import SLOT_PROMPTS, apply_entities, next_missing_slot


def _suggestions(*items):
    return [{"label": label, "value": value} for label, value in items]


def handle_faq(db, state, message, entities, packages, intent=None):
    from app.services.chat.knowledge import answer, catalog_summary

    reply = answer(message, catalog_summary(packages))
    if not reply:
        reply = "I'm not sure about that. I can help with pricing, packages, availability, or starting a booking."
    return (
        reply,
        _suggestions(
            ("Check availability", "check availability"),
            ("View packages", "view packages"),
        ),
        None,
    )


def handle_check_availability(db, state, message, entities, packages, intent=None):
    package_slug = entities.get("package") or state.get("slots", {}).get("package_slug")
    date_str = entities.get("date") or state.get("slots", {}).get("date")
    start_time = entities.get("start_time") or state.get("slots", {}).get("start_time") or "18:00"
    end_time = entities.get("end_time") or state.get("slots", {}).get("end_time") or "22:00"

    if not package_slug or not date_str:
        return (
            "I can check availability for you. Which package and date are you looking at?",
            _suggestions(("View packages", "view packages")),
            None,
        )

    package = get_package(db, package_slug)
    if package is None:
        return (
            f"I couldn't find a package called '{package_slug}'. Here's what we offer.",
            _suggestions(("View packages", "view packages")),
            None,
        )

    try:
        start_utc, end_utc = resolve_window(date_str, start_time, end_time, "America/New_York")
    except Exception:
        return ("I couldn't parse that date/time. Try 'Oct 25, 6pm to 10pm'.", [], None)

    result = check_availability(db, package_slug=package_slug, start_at=start_utc, end_at=end_utc)
    if result["available"]:
        reply = (
            f"Great news — the {package.name} looks available for {date_str} "
            f"{start_time}-{end_time}. Would you like me to build a quote and start a booking?"
        )
        suggestions = _suggestions(("Get a quote", "get quote"), ("Start booking", "start booking"))
    else:
        conflicts = "; ".join(c["name"] for c in result["conflicts"]) or "some gear"
        reply = (
            f"Unfortunately the {package.name} isn't fully available for {date_str} "
            f"{start_time}-{end_time} — {conflicts} is already booked for that window."
        )
        suggestions = []
        for alt in result["alternatives"]:
            suggestions.append((f"Try {alt['name']}", f"check availability {alt['slug']} {date_str}"))
        suggestions.append(("View packages", "view packages"))
    return reply, suggestions, None


def _ensure_package(state, db, entities):
    package_slug = entities.get("package_slug") or state.get("slots", {}).get("package_slug")
    if package_slug:
        package = get_package(db, package_slug)
        if package:
            state.setdefault("slots", {})["package"] = package.name
            state["slots"]["package_slug"] = package.slug
    return state


def handle_start_booking(db, state, message, entities, packages, intent=None):
    state = apply_entities(state, entities)
    state = _ensure_package(state, db, entities)
    slot = next_missing_slot(state)
    if slot is None:
        reply = "I have everything I need. Shall I check availability and build your quote?"
        return reply, _suggestions(("Check availability", "check availability")), None
    return SLOT_PROMPTS[slot], _suggestions(("View packages", "view packages")), None


def handle_collect(db, state, message, entities, packages, intent=None):
    return handle_start_booking(db, state, message, entities, packages, intent)


def handle_confirm(db, state, message, entities, packages, intent=None):
    slots = state.get("slots", {})
    package_slug = slots.get("package_slug")
    date_str = slots.get("date")
    start_time = slots.get("start_time", "18:00")
    end_time = slots.get("end_time", "22:00")
    guests = slots.get("guest_count")
    venue = slots.get("venue", "")
    name = slots.get("name", "")
    email = slots.get("email", "")
    phone = slots.get("phone", "")

    missing = [k for k in ("package_slug", "date", "name", "email") if not slots.get(k)]
    if missing:
        return (
            f"I still need: {', '.join(missing)}. Could you provide those?",
            [],
            None,
        )

    package = get_package(db, package_slug)
    if package is None:
        return (
            "That package is no longer available. Let's pick another.",
            _suggestions(("View packages", "view packages")),
            None,
        )

    try:
        start_utc, end_utc = resolve_window(date_str, start_time, end_time, "America/New_York")
    except Exception:
        return ("I couldn't parse the event date/time. Could you restate it?", [], None)

    class _Data:
        pass

    data = _Data()
    data.package_slug = package_slug
    data.event_date = date.fromisoformat(date_str)
    data.start_time = time.fromisoformat(start_time)
    data.end_time = time.fromisoformat(end_time)
    data.timezone = "America/New_York"
    data.event_type = BookingEventType.OTHER
    data.guest_count = int(guests) if guests else None
    data.venue_name = venue
    data.venue_address = None
    data.venue_notes = None
    data.customer_name = name
    data.customer_email = email
    data.customer_phone = phone
    data.customer_notes = None
    data.add_ons = []
    data.extras = []
    data.promo_code = slots.get("promo_code")
    data.source = BookingSource.CHAT
    data.chat_session_id = None

    try:
        booking = create_booking(db, data)
        db.commit()
        db.refresh(booking)
    except ConflictError as exc:
        conflicts = exc.details.get("conflicts", [])
        details = "; ".join(c["name"] for c in conflicts)
        return (
            f"I tried to book but {details} is already taken for that window. Want a different date or package?",
            _suggestions(("Check availability", "check availability")),
            None,
        )
    except ValidationError as exc:
        return (f"I couldn't complete the booking: {exc.message}", [], None)

    state["confirmed"] = True
    state["booking_reference"] = booking.reference
    reply = (
        f"Booking created! Reference {booking.reference} for the {package.name} on {date_str} "
        f"{start_time}-{end_time}. Total: ${booking.total:.2f} (deposit ${booking.deposit_amount:.2f} due). "
        f"A confirmation has been logged. Would you like anything else?"
    )
    return (
        reply,
        _suggestions(("View my booking", f"lookup {booking.reference}")),
        {
            "reference": booking.reference,
            "total": float(booking.total),
            "package": package.name,
        },
    )


def handle_lookup(db, state, message, entities, packages, intent=None):
    ref = entities.get("reference") or entities.get("booking_reference")
    if not ref:
        return (
            "I can look up your booking. What's your reference number (e.g. FDP-XYZ123)?",
            [],
            None,
        )
    from app.models.booking import Booking

    booking = db.query(Booking).filter(Booking.reference == ref.upper()).first()
    if booking is None:
        return (f"I couldn't find a booking with reference {ref}.", [], None)
    reply = (
        f"Booking {booking.reference} — {booking.package_name} on {booking.event_date} "
        f"({booking.status.value}). Total ${booking.total:.2f}, deposit paid: {booking.deposit_paid}."
    )
    return reply, _suggestions(("Cancel booking", f"cancel {booking.reference}")), None


def handle_cancel(db, state, message, entities, packages, intent=None):
    ref = entities.get("reference")
    if not ref:
        return ("Which booking reference would you like to cancel?", [], None)
    from app.models.booking import Booking

    booking = db.query(Booking).filter(Booking.reference == ref.upper()).first()
    if booking is None:
        return (f"I couldn't find a booking with reference {ref}.", [], None)
    if booking.status == BookingStatus.CANCELLED:
        return (f"Booking {ref} is already cancelled.", [], None)
    transition_status(
        db,
        booking,
        BookingStatus.CANCELLED,
        note="Cancelled via chat",
        changed_by="chatbot",
    )
    db.commit()
    return (
        f"Booking {ref} has been cancelled and any held equipment released.",
        [],
        None,
    )


HANDLERS = {
    "greeting": handle_faq,
    "goodbye": handle_faq,
    "thanks": handle_faq,
    "faq.pricing": handle_faq,
    "faq.packages": handle_faq,
    "faq.package_detail": handle_faq,
    "faq.specs": handle_faq,
    "faq.policies": handle_faq,
    "faq.delivery": handle_faq,
    "faq.contact": handle_faq,
    "faq.availability": handle_faq,
    "check_availability": handle_check_availability,
    "start_booking": handle_start_booking,
    "booking.collect": handle_collect,
    "booking.confirm": handle_confirm,
    "booking.cancel": handle_cancel,
    "lookup_booking": handle_lookup,
}
