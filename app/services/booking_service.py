"""Transactional booking creation and lifecycle."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import lock_equipment
from app.core.errors import NotFoundError, ValidationError
from app.core.time_utils import resolve_window, utcnow
from app.models.booking import (
    Booking,
    BookingAddOn,
    BookingEquipment,
    BookingExtra,
    BookingStatus,
    BookingStatusHistory,
    PaymentStatus,
)
from app.models.enums import ALLOWED_STATUS_TRANSITIONS
from app.services.availability_service import assert_available_within_transaction, hold_window, merge_requirements
from app.services.catalog_service import get_package, package_component_requirements
from app.services.pricing_service import compute_quote, resolve_add_on
from app.services.promo_service import record_promo_use

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_REFERENCE_ATTEMPTS = 10


# ---------------------------------------------------------------- references
def generate_reference() -> str:
    return "FDP-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def _unique_reference(session: Session) -> str:
    for _ in range(_REFERENCE_ATTEMPTS):
        candidate = generate_reference()
        exists = session.execute(select(Booking.id).where(Booking.reference == candidate)).first()
        if exists is None:
            return candidate
    raise RuntimeError("Could not allocate a unique booking reference")  # pragma: no cover


# --------------------------------------------------------------- guest access
def booking_access_token(reference: str) -> str:
    """Private, unguessable token that grants guest access to one booking.

    It is an HMAC of the reference, so it never needs to be stored and stays
    valid for the life of the booking (it changes if SECRET_KEY changes).
    """
    digest = hmac.new(settings.secret_key.encode(), f"booking:{reference}".encode(), hashlib.sha256)
    return digest.hexdigest()[:32]


def verify_booking_access(booking: Booking, *, email: str | None = None, token: str | None = None) -> bool:
    if token and hmac.compare_digest(token, booking_access_token(booking.reference)):
        return True
    if email and booking.customer_email.strip().lower() == email.strip().lower():
        return True
    return False


def booking_manage_url(booking: Booking, *, absolute: bool = False) -> str:
    path = f"/booking/{booking.reference}?t={booking_access_token(booking.reference)}"
    return f"{settings.base_url}{path}" if absolute else path


# ------------------------------------------------------------------- create
def create_booking(session: Session, data, customer_user_id: int | None = None) -> Booking:
    """Create a PENDING booking with collision-checked inventory allocation.

    The whole operation runs inside one transaction: SQLite's ``BEGIN
    IMMEDIATE`` (or PostgreSQL/MySQL ``FOR UPDATE``) serialises concurrent
    writers, and availability is re-checked *inside* that transaction before
    anything is written.
    """
    package = get_package(session, data.package_slug)
    if package is None:
        raise NotFoundError("That package is no longer available")

    # ---- guest-count range ------------------------------------------------
    if data.guest_count is not None:
        if data.guest_count < package.min_guests:
            raise ValidationError(f"{package.name} is designed for at least {package.min_guests} guests")
        if package.max_guests is not None and data.guest_count > package.max_guests:
            raise ValidationError(f"{package.name} supports up to {package.max_guests} guests")

    # ---- resolve the event window ----------------------------------------
    start_utc, end_utc = resolve_window(data.event_date, data.start_time, data.end_time, data.timezone)
    if end_utc <= start_utc:
        raise ValidationError("End time must be after start time")

    now = utcnow()
    if start_utc < now + timedelta(hours=settings.min_lead_time_hours):
        raise ValidationError(f"Bookings need at least {settings.min_lead_time_hours} hours' notice")
    if start_utc > now + timedelta(days=settings.max_booking_days_ahead):
        raise ValidationError(f"Bookings can be made up to {settings.max_booking_days_ahead} days ahead")

    # ---- add-ons: validate and merge duplicates ---------------------------
    add_on_qty: dict[int, int] = {}
    for a in data.add_ons:
        add_on_qty[a.equipment_id] = add_on_qty.get(a.equipment_id, 0) + a.quantity
    add_on_selections = [{"equipment_id": eid, "quantity": qty} for eid, qty in add_on_qty.items()]
    add_on_equipment = {s["equipment_id"]: resolve_add_on(session, s["equipment_id"]) for s in add_on_selections}

    extra_selections = [
        {
            "label": e.label,
            "quantity": e.quantity,
            "unit_price": e.unit_price,
            "unit": e.unit,
            "details": e.details,
        }
        for e in data.extras
    ]

    # ---- quote (server side; client prices are ignored) -------------------
    quote = compute_quote(
        session,
        package=package,
        guest_count=data.guest_count,
        add_on_selections=add_on_selections,
        extra_selections=extra_selections,
        promo_code=data.promo_code,
    )
    if data.promo_code and not quote["promo_valid"]:
        raise ValidationError(quote["promo_message"] or "Promo code is not valid", details={"field": "promo_code"})

    # ---- equipment requirements (package + add-ons, merged per item) -------
    requirements = merge_requirements(package_component_requirements(session, package) + add_on_selections)
    hold_start, hold_end = hold_window(package, start_utc, end_utc)

    # ---- lock + re-check availability inside the transaction --------------
    lock_equipment(session, [r["equipment_id"] for r in requirements])
    assert_available_within_transaction(
        session,
        hold_start_at=hold_start,
        hold_end_at=hold_end,
        requirements=requirements,
    )

    # ---- write the booking ------------------------------------------------
    promo_obj = quote["promo"]
    if promo_obj is not None:
        record_promo_use(session, promo_obj)

    booking = Booking(
        reference=_unique_reference(session),
        customer_name=data.customer_name,
        customer_email=str(data.customer_email).strip(),
        customer_phone=data.customer_phone,
        customer_user_id=customer_user_id,
        package_id=package.id,
        package_name=package.name,
        package_price=quote["package_price"],
        event_date=data.event_date,
        start_time=data.start_time,
        end_time=data.end_time,
        timezone=data.timezone,
        start_at=start_utc,
        end_at=end_utc,
        hold_start_at=hold_start,
        hold_end_at=hold_end,
        event_type=data.event_type,
        guest_count=data.guest_count,
        venue_name=data.venue_name,
        venue_address=data.venue_address,
        venue_notes=data.venue_notes,
        customer_notes=data.customer_notes,
        subtotal=quote["subtotal"],
        extras_total=quote["extras_total"],
        delivery_fee=quote["delivery_fee"],
        discount=quote["discount"],
        tax_rate=quote["tax_rate"],
        tax_amount=quote["tax_amount"],
        total=quote["total"],
        promo_code=promo_obj.code if promo_obj else None,
        promo_id=promo_obj.id if promo_obj else None,
        status=BookingStatus.PENDING,
        payment_status=PaymentStatus.UNPAID,
        deposit_amount=quote["deposit_amount"],
        deposit_paid=False,
        balance_due=quote["total"],
        source=data.source,
        chat_session_id=data.chat_session_id,
        hold_expires_at=now + timedelta(hours=settings.pending_hold_hours),
    )
    session.add(booking)
    session.flush()

    for req in requirements:
        session.add(
            BookingEquipment(
                booking_id=booking.id,
                equipment_id=req["equipment_id"],
                quantity=req["quantity"],
                start_at=hold_start,
                end_at=hold_end,
            )
        )

    for selection in add_on_selections:
        equipment = add_on_equipment[selection["equipment_id"]]
        session.add(
            BookingAddOn(
                booking_id=booking.id,
                equipment_id=equipment.id,
                quantity=selection["quantity"],
                unit_price=equipment.addon_price,
            )
        )

    for selection in extra_selections:
        session.add(
            BookingExtra(
                booking_id=booking.id,
                label=selection["label"],
                quantity=selection["quantity"],
                unit_price=selection["unit_price"],
                unit=selection["unit"],
                details=selection["details"],
            )
        )

    session.add(
        BookingStatusHistory(
            booking_id=booking.id,
            from_status=None,
            to_status=BookingStatus.PENDING,
            note="Booking created",
            changed_by=booking.customer_email,
        )
    )

    session.flush()
    session.refresh(booking)
    return booking


# ---------------------------------------------------------------- lifecycle
def allowed_transitions(booking: Booking) -> list[BookingStatus]:
    return sorted(ALLOWED_STATUS_TRANSITIONS.get(booking.status, frozenset()), key=lambda s: s.value)


def transition_status(
    session: Session,
    booking: Booking,
    to_status: BookingStatus,
    *,
    note: str | None = None,
    changed_by: str | None = None,
) -> Booking:
    allowed = ALLOWED_STATUS_TRANSITIONS.get(booking.status, frozenset())
    if to_status not in allowed:
        raise ValidationError(
            f"Booking {booking.reference} is {booking.status.value} and can't be changed to {to_status.value}"
        )

    from_status = booking.status
    booking.status = to_status
    now = utcnow()

    if to_status == BookingStatus.CONFIRMED:
        booking.confirmed_at = now
        booking.hold_expires_at = None  # confirmed bookings hold stock until the event
    elif to_status == BookingStatus.COMPLETED:
        booking.completed_at = now
    elif to_status in (BookingStatus.CANCELLED, BookingStatus.REJECTED):
        booking.cancelled_at = now
        booking.hold_expires_at = now  # release holds immediately
        if note and not booking.cancel_reason:
            booking.cancel_reason = note

    session.add(
        BookingStatusHistory(
            booking_id=booking.id,
            from_status=from_status,
            to_status=to_status,
            note=note,
            changed_by=changed_by,
        )
    )
    session.flush()
    return booking


def cancellation_block_reason(booking: Booking) -> str | None:
    """Why a *customer* may not cancel this booking right now (``None`` = allowed)."""
    if BookingStatus.CANCELLED not in ALLOWED_STATUS_TRANSITIONS.get(booking.status, frozenset()):
        return f"This booking is already {booking.status.value} and can't be cancelled"
    if booking.status == BookingStatus.CONFIRMED and booking.start_at <= utcnow() + timedelta(
        hours=settings.free_cancel_hours
    ):
        return (
            f"Confirmed bookings can be cancelled online up to {settings.free_cancel_hours} hours before the "
            f"event. Please contact us at {settings.contact_phone} for help."
        )
    return None


def customer_cancel(session: Session, booking: Booking, *, reason: str | None, changed_by: str | None) -> Booking:
    """Cancel on behalf of the customer, enforcing the self-service policy."""
    blocked = cancellation_block_reason(booking)
    if blocked:
        raise ValidationError(blocked)
    return transition_status(
        session,
        booking,
        BookingStatus.CANCELLED,
        note=reason or "Cancelled by customer",
        changed_by=changed_by,
    )


def set_payment(
    session: Session,
    booking: Booking,
    payment_status: PaymentStatus,
    *,
    deposit_amount: Decimal | None = None,
    notes: str | None = None,
) -> Booking:
    """Record a payment update and recompute the outstanding balance.

    * ``paid`` / ``refunded``  -> nothing left to pay
    * ``deposit_paid`` / ``partial`` -> total minus the amount received
      (``deposit_amount``)
    * ``unpaid`` / ``overdue`` -> the full total is outstanding
    """
    total = booking.total or Decimal("0")
    if deposit_amount is not None:
        if deposit_amount > total:
            raise ValidationError("The amount received can't be more than the booking total")
        booking.deposit_amount = deposit_amount

    booking.payment_status = payment_status
    booking.deposit_paid = payment_status in (
        PaymentStatus.PAID,
        PaymentStatus.DEPOSIT_PAID,
        PaymentStatus.PARTIAL,
    )
    if booking.deposit_paid and not booking.deposit_paid_at:
        booking.deposit_paid_at = utcnow()
    if notes is not None:
        booking.payment_notes = notes

    if payment_status in (PaymentStatus.PAID, PaymentStatus.REFUNDED):
        booking.balance_due = Decimal("0.00")
    elif payment_status in (PaymentStatus.DEPOSIT_PAID, PaymentStatus.PARTIAL):
        booking.balance_due = max(Decimal("0"), total - (booking.deposit_amount or Decimal("0")))
    else:
        booking.balance_due = total
    session.flush()
    return booking


def expire_pending_bookings(session: Session) -> int:
    """Expire PENDING bookings whose hold has lapsed and release held equipment.

    A booking is expired when ``hold_expires_at`` is in the past. Expiration
    moves the booking to CANCELLED, which (a) stops its allocations from being
    counted as held inventory and (b) records an audit entry.  The
    ``BookingEquipment`` rows are retained for audit purposes but are ignored by
    the availability engine because CANCELLED is not in HOLDING_STATUSES.

    Returns the number of bookings expired.
    """
    now = utcnow()
    statement = select(Booking).where(
        Booking.status == BookingStatus.PENDING,
        Booking.hold_expires_at.is_not(None),
        Booking.hold_expires_at < now,
    )
    expired = session.execute(statement).scalars().all()
    for booking in expired:
        transition_status(
            session,
            booking,
            BookingStatus.CANCELLED,
            note="Pending hold expired; equipment released",
            changed_by="system",
        )
    session.flush()
    return len(expired)
