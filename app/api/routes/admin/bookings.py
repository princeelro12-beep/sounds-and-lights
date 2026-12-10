"""Admin booking management."""

from __future__ import annotations

from datetime import datetime

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import NotFoundError
from app.models.admin import AdminUser
from app.models.booking import (
    Booking,
    BookingEquipment,
)
from app.schemas.booking import BookingOut, BookingPayment, BookingUpdate
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import selectinload

router = APIRouter(prefix="/bookings", tags=["admin-bookings"])


def _base_query(db: SessionDep):
    return db.query(Booking).options(
        selectinload(Booking.package),
        selectinload(Booking.allocations).selectinload(BookingEquipment.equipment),
        selectinload(Booking.history),
    )


@router.get("", response_model=list[BookingOut])
def list_admin_bookings(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    status: str | None = None,
    q: str | None = None,
    from_date: str | None = Query(None),
    to_date: str | None = Query(None),
):
    statement = _base_query(db)
    if status:
        statement = statement.where(Booking.status == status)
    if q:
        like = f"%{q}%"
        statement = statement.where(
            Booking.reference.ilike(like) | Booking.customer_name.ilike(like) | Booking.customer_email.ilike(like)
        )
    if from_date:
        statement = statement.where(Booking.start_at >= datetime.fromisoformat(from_date))
    if to_date:
        statement = statement.where(Booking.start_at <= datetime.fromisoformat(to_date))
    statement = statement.order_by(Booking.start_at.desc())
    return statement.all()


@router.get("/{booking_id}", response_model=BookingOut)
def get_admin_booking(booking_id: int, db: SessionDep, admin: AdminUser = Depends(require_admin)):
    booking = _base_query(db).where(Booking.id == booking_id).first()
    if booking is None:
        raise NotFoundError("Booking not found")
    return booking


@router.patch("/{booking_id}/status", response_model=BookingOut)
def update_booking_status(
    booking_id: int,
    payload: BookingUpdate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    from app.services.booking_service import transition_status

    booking = _base_query(db).where(Booking.id == booking_id).first()
    if booking is None:
        raise NotFoundError("Booking not found")
    if payload.status is None:
        raise NotFoundError("status is required")
    transition_status(db, booking, payload.status, note=payload.admin_notes, changed_by=admin.username)
    db.commit()
    db.refresh(booking)
    return booking


@router.patch("/{booking_id}/payment", response_model=BookingOut)
def update_booking_payment(
    booking_id: int,
    payload: BookingPayment,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    from app.services.booking_service import set_payment

    booking = _base_query(db).where(Booking.id == booking_id).first()
    if booking is None:
        raise NotFoundError("Booking not found")
    if payload.payment_status is None:
        raise NotFoundError("payment_status is required")
    set_payment(
        db,
        booking,
        payload.payment_status,
        deposit_amount=payload.deposit_amount,
        notes=payload.payment_notes,
    )
    db.commit()
    db.refresh(booking)
    return booking
