"""Customer bookings: create, list, detail and self-service cancel."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep, require_customer
from app.core.errors import NotFoundError
from app.models.booking import Booking, BookingEquipment
from app.models.customer import CustomerUser
from app.models.enums import BookingSource, BookingStatus
from app.schemas.booking import BookingCancelRequest, BookingCreate, BookingOut
from app.services.booking_service import create_booking, customer_cancel
from app.services.email_service import notify_booking_created, notify_status_changed

router = APIRouter(prefix="/api/customer/bookings", tags=["customer-bookings"])


def _base_query(db: SessionDep, customer_id: int):
    return (
        db.query(Booking)
        .options(selectinload(Booking.allocations).selectinload(BookingEquipment.equipment))
        .where(Booking.customer_user_id == customer_id)
    )


@router.post("", response_model=BookingOut, status_code=201)
def create_my_booking(
    booking_in: BookingCreate,
    db: SessionDep,
    background: BackgroundTasks,
    customer: CustomerUser = Depends(require_customer),
):
    # Bookings made from the portal always belong to the signed-in customer.
    booking_in.customer_name = booking_in.customer_name or customer.full_name or customer.username
    booking_in.customer_email = customer.email
    booking_in.source = BookingSource.CUSTOMER_PORTAL
    booking_in.chat_session_id = None
    booking = create_booking(db, booking_in, customer_user_id=customer.id)
    db.commit()
    db.refresh(booking)
    background.add_task(notify_booking_created, booking)
    return booking


@router.get("", response_model=list[BookingOut])
def list_my_bookings(
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
    status: BookingStatus | None = Query(None),
):
    statement = _base_query(db, customer.id)
    if status:
        statement = statement.where(Booking.status == status)
    return statement.order_by(Booking.start_at.desc()).all()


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
    background: BackgroundTasks,
    customer: CustomerUser = Depends(require_customer),
):
    booking = _base_query(db, customer.id).where(Booking.id == booking_id).first()
    if booking is None:
        raise NotFoundError("Booking not found")
    customer_cancel(db, booking, reason=payload.cancel_reason, changed_by=customer.email)
    db.commit()
    db.refresh(booking)
    background.add_task(notify_status_changed, booking, None)
    return booking
