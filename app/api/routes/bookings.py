"""Public booking routes: create, lookup, cancel."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time_utils import utcnow
from app.models.booking import Booking, BookingEquipment, BookingStatus
from app.models.enums import ALLOWED_STATUS_TRANSITIONS
from app.schemas.booking import (
    BookingCancelRequest,
    BookingCreate,
    BookingOut,
    BookingQuote,
    BookingQuoteRequest,
)
from app.services.booking_service import create_booking, transition_status
from app.services.catalog_service import get_package
from app.services.pricing_service import compute_quote

router = APIRouter(prefix="/api/bookings", tags=["bookings"])


@router.post("", response_model=BookingOut, status_code=201)
def create_booking_route(booking_in: BookingCreate, db: SessionDep):
    try:
        booking = create_booking(db, booking_in)
    except ConflictError as exc:
        return JSONResponse(status_code=409, content=exc.to_payload())
    db.commit()
    db.refresh(booking)
    return booking


@router.get("/{reference}", response_model=BookingOut)
def lookup_booking_route(db: SessionDep, reference: str, email: str | None = Query(None)):
    booking = (
        db.query(Booking)
        .where(Booking.reference == reference)
        .options(selectinload(Booking.allocations).selectinload(BookingEquipment.equipment))
        .first()
    )
    if booking is None:
        raise NotFoundError("Booking not found")
    if email and booking.customer_email.lower() != email.strip().lower():
        raise NotFoundError("Booking not found")
    return booking


@router.post("/{reference}/cancel", response_model=BookingOut)
def cancel_booking_route(
    db: SessionDep,
    reference: str,
    payload: BookingCancelRequest,
    email: str | None = Query(None),
):
    booking = db.query(Booking).where(Booking.reference == reference).first()
    if booking is None:
        raise NotFoundError("Booking not found")
    if email and booking.customer_email.lower() != email.strip().lower():
        raise NotFoundError("Booking not found")

    allowed = ALLOWED_STATUS_TRANSITIONS.get(booking.status, frozenset())
    if BookingStatus.CANCELLED not in allowed:
        raise ValidationError(f"Booking {reference} cannot be cancelled in its current state")

    if booking.status == BookingStatus.CONFIRMED:
        if booking.start_at <= utcnow() + timedelta(hours=settings.free_cancel_hours):
            raise ValidationError(
                f"Confirmed bookings can only be cancelled more than "
                f"{settings.free_cancel_hours} hours before the event"
            )

    transition_status(
        db,
        booking,
        BookingStatus.CANCELLED,
        note=payload.cancel_reason or "Cancelled by customer",
    )
    db.commit()
    db.refresh(booking)
    return booking


@router.post("/quote", response_model=BookingQuote)
def quote_route(quote_in: BookingQuoteRequest, db: SessionDep):
    package = get_package(db, quote_in.package_slug)
    if package is None:
        raise NotFoundError("Package not found")
    add_on_selections = [{"equipment_id": a.equipment_id, "quantity": a.quantity} for a in quote_in.add_ons]
    extra_selections = [
        {
            "label": e.label,
            "quantity": e.quantity,
            "unit_price": e.unit_price,
            "unit": e.unit,
            "details": e.details,
        }
        for e in quote_in.extras
    ]
    quote = compute_quote(
        db,
        package=package,
        guest_count=quote_in.guest_count,
        add_on_selections=add_on_selections,
        extra_selections=extra_selections,
        promo_code=quote_in.promo_code,
    )
    return BookingQuote(
        package_slug=quote_in.package_slug,
        package_price=quote["package_price"],
        extras_total=quote["extras_total"],
        delivery_fee=quote["delivery_fee"],
        discount=quote["discount"],
        tax_rate=quote["tax_rate"],
        tax_amount=quote["tax_amount"],
        total=quote["total"],
        deposit_amount=quote["deposit_amount"],
        balance_due=quote["balance_due"],
        breakdown=quote["breakdown"],
    )
