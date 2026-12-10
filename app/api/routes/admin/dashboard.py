"""Admin dashboard & stats."""

from __future__ import annotations

from datetime import timedelta

from app.api.deps import SessionDep, require_admin
from app.core.time_utils import utcnow
from app.models.admin import AdminUser
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.equipment import Equipment
from app.schemas.admin import AdminStats
from fastapi import APIRouter, Depends
from sqlalchemy import func, select

router = APIRouter(prefix="/dashboard", tags=["admin-dashboard"])


@router.get("/stats", response_model=AdminStats)
def dashboard_stats(db: SessionDep, admin: AdminUser = Depends(require_admin)):
    now = utcnow()
    total = db.scalar(select(func.count(Booking.id))) or 0
    pending = db.scalar(select(func.count(Booking.id)).where(Booking.status == BookingStatus.PENDING)) or 0
    confirmed = db.scalar(select(func.count(Booking.id)).where(Booking.status == BookingStatus.CONFIRMED)) or 0
    upcoming = (
        db.scalar(
            select(func.count(Booking.id)).where(Booking.start_at >= now, Booking.start_at < now + timedelta(days=7))
        )
        or 0
    )
    revenue = (
        db.scalar(
            select(func.coalesce(func.sum(Booking.total), 0)).where(
                Booking.status.in_([BookingStatus.CONFIRMED, BookingStatus.COMPLETED]),
                Booking.created_at >= now.replace(day=1, hour=0, minute=0, second=0, microsecond=0),
            )
        )
        or 0
    )
    active_inventory = db.scalar(select(func.count(Equipment.id)).where(Equipment.is_active)) or 0
    return AdminStats(
        total_bookings=int(total),
        pending_bookings=int(pending),
        confirmed_bookings=int(confirmed),
        upcoming_events_7d=int(upcoming),
        revenue_month_to_date=float(revenue),
        active_inventory_items=int(active_inventory),
    )
