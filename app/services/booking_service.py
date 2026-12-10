"""Transactional booking creation and lifecycle."""

from __future__ import annotations

import random
from datetime import timedelta
from decimal import Decimal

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
from app.models.equipment import Equipment
from app.services.availability_service import assert_available_within_transaction
from app.services.catalog_service import get_package, package_component_requirements
from app.services.pricing_service import compute_quote
from app.services.promo_service import resolve_promo, record_promo_use
from sqlalchemy import select
from sqlalchemy.orm import Session

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_reference() -> str:
    return "FDP-" + "".join(random.choice(_ALPHABET) for _ in range(6))


def create_booking(session: Session, data) -> Booking:
    """Create a PENDING booking with collision-checked inventory allocation.

    The whole operation runs inside one transaction: SQLite's ``BEGIN
    IMMEDIATE`` (or PostgreSQL ``FOR UPDATE``) serialises concurrent writers,
    and availability is re-checked *inside* that transaction before anything
    is written.
    """
    package = get_package(session, data.package_slug)
    if package is None:
        raise NotFoundError("Package not found")

    # ---- guest-count range ------------------------------------------------
    if data.guest_count is not None:
        if data.guest_count < package.min_guests:
            raise ValidationError(f"This package requires at least {package.min_guests} guests")
        if package.max_guests is not None and data.guest_count > package.max_guests:
            raise ValidationError(f"This package supports up to {package.max_guests} guests")

    # ---- resolve the event window ----------------------------------------
    start_utc, end_utc = resolve_window(data.event_date, data.start_time, data.end_time, data.timezone)
    if end_utc <= start_utc:
        raise ValidationError("End time must be after start time")

    now = utcnow()
    if start_utc < now + timedelta(hours=settings.min_lead_time_hours):
        raise ValidationError(f"Bookings must be at least {settings.min_lead_time_hours} hours ahead")
    if start_utc > now + timedelta(days=settings.max_booking_days_ahead):
        raise ValidationError(f"Cannot book more than {settings.max_booking_days_ahead} days ahead")

    # ---- quote (server side; client prices are ignored) -------------------
    add_on_selections = [{"equipment_id": a.equipment_id, "quantity": a.quantity} for a in data.add_ons]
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
    quote = compute_quote(
        session,
        package=package,
        guest_count=data.guest_count,
        add_on_selections=add_on_selections,
        extra_selections=extra_selections,
        promo_code=data.promo_code,
    )

    # ---- equipment requirements (package + add-ons) -----------------------
    requirements = package_component_requirements(session, package)
    for selection in add_on_selections:
        requirements.append(
            {
                "equipment_id": selection["equipment_id"],
                "quantity": selection["quantity"],
            }
        )

    # ---- lock + re-check availability inside the transaction --------------
    lock_equipment(session, [r["equipment_id"] for r in requirements])
    assert_available_within_transaction(
        session,
        booking_start_at=start_utc,
        booking_end_at=end_utc,
        requirements=requirements,
    )

    # ---- write the booking ------------------------------------------------
    promo_resolved = resolve_promo(session, data.promo_code, quote["subtotal"])
    discount = promo_resolved["discount"] if promo_resolved["valid"] else Decimal("0")
    promo_obj = promo_resolved.get("promo")
    promo_id = promo_obj.id if promo_obj else None
    if promo_resolved["valid"] and promo_obj is not None:
        record_promo_use(session, promo_obj)

    hold_start = start_utc - timedelta(minutes=package.setup_minutes)
    hold_end = end_utc + timedelta(minutes=package.teardown_minutes)

    booking = Booking(
        reference=generate_reference(),
        customer_name=data.customer_name,
        customer_email=data.customer_email,
        customer_phone=data.customer_phone,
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
        discount=discount,
        tax_rate=quote["tax_rate"],
        tax_amount=quote["tax_amount"],
        total=quote["total"],
        promo_code=data.promo_code,
        promo_id=promo_id,
        status=BookingStatus.PENDING,
        payment_status=PaymentStatus.UNPAID,
        deposit_amount=quote["deposit_amount"],
        deposit_paid=False,
        balance_due=quote["balance_due"],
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
        equipment = session.get(Equipment, selection["equipment_id"])
        session.add(
            BookingAddOn(
                booking_id=booking.id,
                equipment_id=selection["equipment_id"],
                quantity=selection["quantity"],
                unit_price=(equipment.addon_price if equipment and equipment.is_addon else equipment.unit_price),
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
            changed_by=data.customer_email,
        )
    )

    session.flush()
    return booking


def transition_status(
    session: Session,
    booking: Booking,
    to_status: BookingStatus,
    *,
    note: str | None = None,
    changed_by: str | None = None,
) -> Booking:
    from app.models.enums import ALLOWED_STATUS_TRANSITIONS

    allowed = ALLOWED_STATUS_TRANSITIONS.get(booking.status, frozenset())
    if to_status not in allowed:
        raise ValidationError(
            f"Cannot move booking {booking.reference} from {booking.status.value} to {to_status.value}"
        )

    from_status = booking.status
    booking.status = to_status

    if to_status == BookingStatus.CONFIRMED:
        booking.confirmed_at = utcnow()
    elif to_status == BookingStatus.COMPLETED:
        booking.completed_at = utcnow()
    elif to_status in (BookingStatus.CANCELLED, BookingStatus.REJECTED):
        booking.cancelled_at = utcnow()
        booking.hold_expires_at = utcnow()  # release holds immediately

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


def set_payment(
    session: Session,
    booking: Booking,
    payment_status: PaymentStatus,
    *,
    deposit_amount: Decimal | None = None,
    notes: str | None = None,
) -> Booking:
    booking.payment_status = payment_status
    if deposit_amount is not None:
        booking.deposit_amount = deposit_amount
    booking.deposit_paid = payment_status in (
        PaymentStatus.PAID,
        PaymentStatus.DEPOSIT_PAID,
    )
    if booking.deposit_paid and not booking.deposit_paid_at:
        booking.deposit_paid_at = utcnow()
    booking.payment_notes = notes
    booking.balance_due = max(
        Decimal("0"),
        booking.total - booking.deposit_amount if booking.deposit_paid else booking.total,
    )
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
        Booking.hold_expires_at is not None,
        Booking.hold_expires_at < now,
    )
    expired = session.execute(statement).scalars().all()
    count = 0
    for booking in expired:
        transition_status(
            session,
            booking,
            BookingStatus.CANCELLED,
            note="Pending hold expired; equipment released",
            changed_by="system",
        )
        count += 1
    session.flush()
    return count
