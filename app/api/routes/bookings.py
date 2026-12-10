"""Public booking routes: quote, create, lookup, cancel.

Guests (no account) access their booking with either the email address used
to book or the private ``token`` returned at creation / sent by email.
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep, get_current_customer
from app.core.errors import NotFoundError
from app.models.booking import Booking, BookingEquipment
from app.models.customer import CustomerUser
from app.models.enums import BookingSource
from app.schemas.booking import (
    BookingCancelRequest,
    BookingCreate,
    BookingCreatedOut,
    BookingOut,
    BookingQuote,
    BookingQuoteRequest,
)
from app.services.booking_service import (
    booking_access_token,
    create_booking,
    customer_cancel,
    verify_booking_access,
)
from app.services.catalog_service import get_package
from app.services.email_service import notify_booking_created
from app.services.pricing_service import compute_quote

router = APIRouter(prefix="/api/bookings", tags=["bookings"])

_NOT_FOUND = "We couldn't find a booking with that reference and email. Please check and try again."


def _load(db, reference: str) -> Booking | None:
    return (
        db.query(Booking)
        .where(Booking.reference == reference.strip().upper())
        .options(selectinload(Booking.allocations).selectinload(BookingEquipment.equipment))
        .first()
    )


def _authorised(
    booking: Booking | None,
    *,
    email: str | None,
    token: str | None,
    customer: CustomerUser | None,
) -> Booking:
    if booking is None:
        raise NotFoundError(_NOT_FOUND)
    if customer is not None and booking.customer_user_id == customer.id:
        return booking
    if not verify_booking_access(booking, email=email, token=token):
        raise NotFoundError(_NOT_FOUND)
    return booking


@router.post("/quote", response_model=BookingQuote)
def quote_route(quote_in: BookingQuoteRequest, db: SessionDep):
    package = get_package(db, quote_in.package_slug)
    if package is None:
        raise NotFoundError("Package not found")
    quote = compute_quote(
        db,
        package=package,
        guest_count=quote_in.guest_count,
        add_on_selections=[{"equipment_id": a.equipment_id, "quantity": a.quantity} for a in quote_in.add_ons],
        extra_selections=[e.model_dump() for e in quote_in.extras],
        promo_code=quote_in.promo_code,
    )
    fields = {k: v for k, v in quote.items() if k in BookingQuote.model_fields}
    return BookingQuote(package_slug=quote_in.package_slug, **fields)


@router.post("", response_model=BookingCreatedOut, status_code=201)
def create_booking_route(
    booking_in: BookingCreate,
    db: SessionDep,
    background: BackgroundTasks,
    customer: CustomerUser | None = Depends(get_current_customer),
):
    # the client never chooses where a booking came from
    booking_in.source = BookingSource.CUSTOMER_PORTAL if customer else BookingSource.WEB
    booking_in.chat_session_id = None
    booking = create_booking(db, booking_in, customer_user_id=customer.id if customer else None)
    db.commit()
    db.refresh(booking)
    background.add_task(notify_booking_created, booking)
    out = BookingOut.model_validate(booking).model_dump()
    return BookingCreatedOut(**out, access_token=booking_access_token(booking.reference))


@router.get("/{reference}", response_model=BookingOut)
def lookup_booking_route(
    db: SessionDep,
    reference: str,
    email: str | None = Query(None, max_length=200),
    token: str | None = Query(None, max_length=64),
    customer: CustomerUser | None = Depends(get_current_customer),
):
    return _authorised(_load(db, reference), email=email, token=token, customer=customer)


@router.post("/{reference}/cancel", response_model=BookingOut)
def cancel_booking_route(
    db: SessionDep,
    reference: str,
    payload: BookingCancelRequest,
    background: BackgroundTasks,
    email: str | None = Query(None, max_length=200),
    token: str | None = Query(None, max_length=64),
    customer: CustomerUser | None = Depends(get_current_customer),
):
    from app.services.email_service import notify_status_changed

    booking = _authorised(_load(db, reference), email=email, token=token, customer=customer)
    customer_cancel(db, booking, reason=payload.cancel_reason, changed_by=booking.customer_email)
    db.commit()
    db.refresh(booking)
    background.add_task(notify_status_changed, booking, None)
    return booking
