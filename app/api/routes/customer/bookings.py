"""Customer bookings: my bookings and self-service cancel."""

from __future__ import annotations

from app.api.deps import SessionDep, require_customer
from app.core.errors import NotFoundError, ValidationError
from app.models.booking import Booking, BookingStatus
from app.models.customer import CustomerUser
from app.models.enums import ALLOWED_STATUS_TRANSITIONS
from app.schemas.booking import BookingCancelRequest, BookingOut
from app.services.booking_service import transition_status
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import selectinload

router = APIRouter(prefix="/api/customer/bookings", tags=["customer-bookings"])


def _base_query(db: SessionDep, customer_id: int):
    return (
        db.query(Booking)
        .options(selectinload(Booking.allocations).selectinload(Booking.allocations.property.entity.class_.equipment) if False else selectinload(Booking.allocations))
        .where(Booking.customer_user_id == customer_id)
    )


@router.get("", response_model=list[BookingOut])
def list_my_bookings(
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
    status: str | None = Query(None),
):
    statement = _base_query(db, customer.id)
    if status:
        statement = statement.where(Booking.status == status)
    statement = statement.order_by(Booking.start_at.desc())
    return statement.all()


@router.get("/{booking_id}", response_model=BookingOut)
def get_my_booking(
    booking_id: int,
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
):
    booking = _base_query(db, customer.id).where(Booking.id == booking_id).first()
    if booking is None:
        raise NotFoundError("Booking not found")
    return booking


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_my_booking(
    booking_id: int,
    payload: BookingCancelRequest,
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
):
    booking = _base_query(db, customer.id).where(Booking.id == booking_id).first()
    if booking is None:
        raise NotFoundError("Booking not found")

    allowed = ALLOWED_STATUS_TRANSITIONS.get(booking.status, frozenset())
    if BookingStatus.CANCELLED not in allowed:
        raise ValidationError(f"Booking {booking.reference} cannot be cancelled")

    transition_status(
        db,
        booking,
        BookingStatus.CANCELLED,
        note=payload.cancel_reason or "Cancelled by customer",
        changed_by=customer.email,
    )
    db.commit()
    db.refresh(booking)
    return booking
