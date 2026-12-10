"""Per-intent chatbot handlers.

Uniform signature: ``(db, state, message, entities, packages, intent=None)``.
All writes go through the same booking/availability services the REST API uses.
"""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError

from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time_utils import format_date_long, format_time12, resolve_window
from app.models.booking import Booking
from app.models.enums import BookingEventType, BookingSource
from app.schemas.booking import BookingCreate
from app.services.availability_service import check_availability
from app.services.booking_service import booking_manage_url, create_booking, customer_cancel
from app.services.catalog_service import get_package
from app.services.chat.dialog import SLOT_PROMPTS, apply_entities, next_missing_slot


def _suggestions(*items):
    return [{"label": label, "value": value} for label, value in items]


def _find_booking(db, ref: str) -> Booking | None:
    return db.query(Booking).filter(Booking.reference == ref.strip().upper()).first()


def _verified_email(state) -> str:
    return (state.get("slots", {}).get("email") or "").strip().lower()


def _owns(state, booking: Booking) -> bool:
    """Chat users must tell us the booking's email before we reveal or change it."""
    email = _verified_email(state)
    return bool(email) and email == booking.customer_email.strip().lower()


def handle_faq(db, state, message, entities, packages, intent=None):
    from app.services.chat.knowledge import answer, catalog_summary

    reply = answer(message, catalog_summary(packages), packages)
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
    package_slug = entities.get("package_slug") or state.get("slots", {}).get("package_slug")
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
        start_utc, end_utc = resolve_window(date_str, start_time, end_time, settings.default_timezone)
    except Exception:
        return ("I couldn't parse that date/time. Try 'Dec 20, 6pm to 10pm'.", [], None)

    try:
        result = check_availability(db, package_slug=package.slug, start_at=start_utc, end_at=end_utc)
    except (ValidationError, NotFoundError) as exc:
        return (f"I couldn't check that: {exc.message}", [], None)
    when = f"{format_date_long(date_str)}, {format_time12(start_time)}–{format_time12(end_time)}"
    if result["available"]:
        reply = (
            f"Great news — the {package.name} looks available on {when}. "
            "Would you like me to start a booking?"
        )
        suggestions = _suggestions(("Start booking", "start booking"), ("See package", "view packages"))
    else:
        conflicts = "; ".join(c["name"] for c in result["conflicts"]) or "some gear"
        reply = (
            f"Unfortunately the {package.name} isn't fully available on {when} — "
            f"{conflicts} is already booked for that window."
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
    labels = {"package_slug": "package", "date": "event date", "name": "your name", "email": "your email"}
    missing = [labels[k] for k in labels if not slots.get(k)]
    if missing:
        return (f"I still need {', '.join(missing)}. Could you share those?", [], None)

    package = get_package(db, slots["package_slug"])
    if package is None:
        return (
            "That package is no longer available. Let's pick another.",
            _suggestions(("View packages", "view packages")),
            None,
        )

    guests = slots.get("guest_count")
    promo_note = ""
    promo_code = slots.get("promo_code")
    if promo_code:
        from decimal import Decimal

        from app.services.promo_service import resolve_promo

        check = resolve_promo(db, promo_code, Decimal("1000000"))
        if not check["valid"]:
            promo_note = f" (I left out promo code {promo_code}: {check['reason'].lower()}.)"
            promo_code = None
    try:
        data = BookingCreate(
            package_slug=package.slug,
            event_date=slots["date"],
            start_time=slots.get("start_time") or "18:00",
            end_time=slots.get("end_time") or "22:00",
            timezone=settings.default_timezone,
            event_type=BookingEventType.OTHER,
            guest_count=int(guests) if guests else None,
            venue_name=slots.get("venue") or None,
            customer_name=slots.get("name", ""),
            customer_email=slots.get("email", ""),
            customer_phone=slots.get("phone") or None,
            promo_code=promo_code,
            source=BookingSource.CHAT,
        )
    except PydanticValidationError as exc:
        field = exc.errors()[0].get("loc", ["details"])[-1] if exc.errors() else "details"
        return (f"Something looks off with your {str(field).replace('_', ' ')}. Could you restate it?", [], None)

    try:
        booking = create_booking(db, data)
        db.commit()
        db.refresh(booking)
    except ConflictError as exc:
        details = "; ".join(c["name"] for c in exc.details.get("conflicts", [])) or "some equipment"
        return (
            f"I tried to book but {details} is already taken for that window. Want a different date or package?",
            _suggestions(("Check availability", "check availability")),
            None,
        )
    except (ValidationError, NotFoundError) as exc:
        db.rollback()
        return (f"I couldn't complete the booking: {exc.message}", [], None)

    from app.services.email_service import notify_booking_created

    notify_booking_created(booking)
    state["confirmed"] = True
    state["booking_reference"] = booking.reference
    money = settings.format_money
    when = f"{format_time12(booking.start_time)}–{format_time12(booking.end_time)}"
    reply = (
        f"Booking request sent! Your reference is {booking.reference} for the {package.name} on "
        f"{format_date_long(booking.event_date)}, {when}. "
        f"Total {money(booking.total)} — a deposit of {money(booking.deposit_amount)} confirms it. "
        f"We've emailed you a link to manage it.{promo_note} Anything else?"
    )
    return (
        reply,
        [],
        {
            "reference": booking.reference,
            "total": float(booking.total),
            "package": package.name,
            "manage_url": booking_manage_url(booking),
        },
    )


def handle_lookup(db, state, message, entities, packages, intent=None):
    ref = entities.get("reference") or entities.get("booking_reference")
    if not ref:
        return ("I can look up your booking. What's your reference number (e.g. FDP-XYZ123)?", [], None)
    booking = _find_booking(db, ref)
    if booking is None or not _owns(state, booking):
        # same answer whether or not the reference exists, so references can't be probed
        return (
            f"To protect your privacy, please tell me the email address you used for booking {ref.upper()} "
            "(or use the Manage booking page).",
            _suggestions(("Manage booking page", "how do I manage my booking")),
            None,
        )
    reply = (
        f"Booking {booking.reference} — {booking.package_name} on {format_date_long(booking.event_date)} is "
        f"{booking.status.value}. Total {settings.format_money(booking.total)}, "
        f"balance due {settings.format_money(booking.balance_due)}."
    )
    return reply, _suggestions(("Cancel booking", f"cancel {booking.reference}")), None


def handle_cancel(db, state, message, entities, packages, intent=None):
    ref = entities.get("reference")
    if not ref:
        return ("Which booking reference would you like to cancel?", [], None)
    booking = _find_booking(db, ref)
    if booking is None or not _owns(state, booking):
        return (
            f"Before I can cancel {ref.upper()}, please tell me the email address used for that booking.",
            [],
            None,
        )
    try:
        customer_cancel(db, booking, reason="Cancelled via chat assistant", changed_by=booking.customer_email)
        db.commit()
    except ValidationError as exc:
        db.rollback()
        return (exc.message, [], None)

    from app.services.email_service import notify_status_changed

    notify_status_changed(booking)
    return (f"Booking {booking.reference} has been cancelled and the equipment released.", [], None)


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
