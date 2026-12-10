"""Admin booking management."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import NotFoundError, ValidationError
from app.models.admin import AdminUser
from app.models.booking import Booking, BookingEquipment
from app.models.enums import BookingStatus, PaymentStatus
from app.schemas.booking import BookingOut, BookingPayment, BookingUpdate
from app.services.booking_service import allowed_transitions, set_payment, transition_status
from app.services.email_service import notify_status_changed

router = APIRouter(prefix="/bookings", tags=["admin-bookings"])


class AdminBookingOut(BookingOut):
    """Booking plus the actions an admin may take next."""

    allowed_statuses: list[BookingStatus] = []


def _base_query(db: SessionDep):
    return db.query(Booking).options(
        selectinload(Booking.package),
        selectinload(Booking.allocations).selectinload(BookingEquipment.equipment),
        selectinload(Booking.history),
    )


def _out(booking: Booking) -> AdminBookingOut:
    data = BookingOut.model_validate(booking).model_dump()
    return AdminBookingOut(**data, allowed_statuses=allowed_transitions(booking))


def _get(db, booking_id: int) -> Booking:
    booking = _base_query(db).where(Booking.id == booking_id).first()
    if booking is None:
        raise NotFoundError("Booking not found")
    return booking


@router.get("", response_model=list[AdminBookingOut])
def list_admin_bookings(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    status: BookingStatus | None = Query(None),
    payment_status: PaymentStatus | None = Query(None),
    q: str | None = Query(None, max_length=200),
    from_date: date | None = Query(None, description="Events starting on/after this date"),
    to_date: date | None = Query(None, description="Events starting on/before this date"),
    limit: int = Query(500, ge=1, le=2000),
):
    statement = _base_query(db)
    if status:
        statement = statement.where(Booking.status == status)
    if payment_status:
        statement = statement.where(Booking.payment_status == payment_status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                Booking.reference.ilike(like),
                Booking.customer_name.ilike(like),
                Booking.customer_email.ilike(like),
                Booking.package_name.ilike(like),
                Booking.venue_name.ilike(like),
            )
        )
    # event_date is the venue's local calendar date — the natural thing to filter on
    if from_date:
        statement = statement.where(Booking.event_date >= from_date)
    if to_date:
        statement = statement.where(Booking.event_date <= to_date)
    statement = statement.order_by(Booking.start_at.desc()).limit(limit)
    return [_out(b) for b in statement.all()]


@router.get("/{booking_id}", response_model=AdminBookingOut)
def get_admin_booking(booking_id: int, db: SessionDep, admin: AdminUser = Depends(require_admin)):
    return _out(_get(db, booking_id))


@router.get("/{booking_id}/history")
def get_booking_history(booking_id: int, db: SessionDep, admin: AdminUser = Depends(require_admin)):
    booking = _get(db, booking_id)
    return [
        {
            "from_status": h.from_status.value if h.from_status else None,
            "to_status": h.to_status.value,
            "note": h.note,
            "changed_by": h.changed_by,
            "created_at": h.created_at.isoformat(),
        }
        for h in booking.history
    ]


@router.patch("/{booking_id}/status", response_model=AdminBookingOut)
def update_booking_status(
    booking_id: int,
    payload: BookingUpdate,
    db: SessionDep,
    background: BackgroundTasks,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    booking = _get(db, booking_id)
    if payload.status is None:
        raise ValidationError("Choose a new status")
    note = (payload.admin_notes or "").strip() or None
    transition_status(db, booking, payload.status, note=note, changed_by=admin.username)
    if note:
        booking.admin_notes = note
    db.commit()
    db.refresh(booking)
    background.add_task(notify_status_changed, booking, note)
    return _out(booking)


@router.patch("/{booking_id}/payment", response_model=AdminBookingOut)
def update_booking_payment(
    booking_id: int,
    payload: BookingPayment,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    booking = _get(db, booking_id)
    if payload.payment_status is None:
        raise ValidationError("Choose a payment status")
    set_payment(
        db,
        booking,
        payload.payment_status,
        deposit_amount=payload.deposit_amount,
        notes=payload.payment_notes,
    )
    db.commit()
    db.refresh(booking)
    return _out(booking)
