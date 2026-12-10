"""Admin earnings routes.

All figures come from one query over the bookings in range and are
aggregated in Python — a rental business has hundreds to a few thousand
bookings, so this is both simpler and far faster than one query per bucket.

Revenue is grouped by **event date** (when the job happens), which is how a
rental business recognises income.  Cancelled and rejected bookings never
count as revenue.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.deps import SessionDep, require_admin
from app.core.errors import ValidationError
from app.core.time_utils import to_local, utcnow
from app.models.booking import Booking
from app.models.enums import BookingStatus, PackageCategory, PaymentStatus
from app.models.package import Package
from app.schemas.admin import EarningsOut

router = APIRouter(prefix="/earnings", tags=["admin-earnings"])

EARNING = (BookingStatus.CONFIRMED, BookingStatus.COMPLETED)
LIVE = (BookingStatus.PENDING, BookingStatus.CONFIRMED, BookingStatus.COMPLETED)
MAX_DAYS = 3 * 366  # longer ranges are trimmed to the most recent three years


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_months(d: date, months: int) -> date:
    month = d.month - 1 + months
    return date(d.year + month // 12, month % 12 + 1, 1)


@router.get("", response_model=EarningsOut)
def get_earnings(
    db: SessionDep,
    admin=Depends(require_admin),
    from_date: date | None = Query(None, description="Events on/after this date (YYYY-MM-DD)"),
    to_date: date | None = Query(None, description="Events on/before this date (YYYY-MM-DD)"),
    package_category: PackageCategory | None = Query(None),
):
    today = to_local(utcnow()).date()
    if from_date and to_date and to_date < from_date:
        raise ValidationError("'To' date must be on or after 'from' date")
    period_from = from_date or (today - timedelta(days=29))
    period_to = to_date or today
    if (period_to - period_from).days > MAX_DAYS:
        period_from = period_to - timedelta(days=MAX_DAYS)

    statement = select(Booking).where(Booking.status.in_(LIVE))
    if package_category is not None:
        statement = statement.join(Package, Package.id == Booking.package_id).where(
            Package.category == package_category
        )
    bookings = db.execute(statement).scalars().all()

    def in_period(b: Booking) -> bool:
        return period_from <= b.event_date <= period_to

    earning = [b for b in bookings if b.status in EARNING]
    period_earning = [b for b in earning if in_period(b)]

    def total(rows) -> float:
        return float(sum((b.total or Decimal("0")) for b in rows))

    collected = float(sum(b.amount_paid for b in period_earning))
    summary = {
        "total_revenue": total(earning),
        "revenue_this_period": total(period_earning),
        "confirmed_bookings": sum(1 for b in period_earning if b.status == BookingStatus.CONFIRMED),
        "completed_bookings": sum(1 for b in period_earning if b.status == BookingStatus.COMPLETED),
        "pending_payments": float(
            sum(
                b.balance_due or 0
                for b in bookings
                if b.payment_status not in (PaymentStatus.PAID, PaymentStatus.REFUNDED, PaymentStatus.OVERDUE)
            )
        ),
        "overdue_payments": float(
            sum(b.balance_due or 0 for b in bookings if b.payment_status == PaymentStatus.OVERDUE)
        ),
        "collected": collected,
        "average_booking_value": (total(period_earning) / len(period_earning)) if period_earning else 0.0,
    }

    # ---- timelines --------------------------------------------------------
    by_day: dict[date, list[Booking]] = defaultdict(list)
    for b in earning:
        by_day[b.event_date].append(b)

    revenue_by_day = []
    day = period_from
    while day <= period_to:
        rows = by_day.get(day, [])
        revenue_by_day.append({"period": day.isoformat(), "revenue": total(rows), "bookings_count": len(rows)})
        day += timedelta(days=1)

    revenue_by_week = []
    week = period_from - timedelta(days=period_from.weekday())
    while week <= period_to:
        end = week + timedelta(days=6)
        rows = [b for b in earning if week <= b.event_date <= end]
        revenue_by_week.append(
            {"period": f"{week.isoformat()} to {end.isoformat()}", "revenue": total(rows), "bookings_count": len(rows)}
        )
        week += timedelta(days=7)

    revenue_by_month = []
    month = _month_start(period_from) if from_date else _add_months(_month_start(today), -11)
    last_month = _month_start(period_to)
    while month <= last_month:
        nxt = _add_months(month, 1)
        rows = [b for b in earning if month <= b.event_date < nxt]
        revenue_by_month.append(
            {"period": month.strftime("%Y-%m"), "revenue": total(rows), "bookings_count": len(rows)}
        )
        month = nxt

    # ---- by package -------------------------------------------------------
    pkg: dict[int, dict] = {}
    for b in period_earning:
        row = pkg.setdefault(
            b.package_id,
            {"package_id": b.package_id, "package_name": b.package_name, "total_revenue": 0.0, "bookings_count": 0},
        )
        row["total_revenue"] += float(b.total or 0)
        row["bookings_count"] += 1
    revenue_by_package = sorted(pkg.values(), key=lambda r: r["total_revenue"], reverse=True)

    # ---- payment breakdown (live bookings in the period) --------------------
    breakdown = dict.fromkeys(("paid", "deposit_paid", "unpaid", "overdue"), 0.0)
    counts = dict.fromkeys(breakdown, 0)
    for b in bookings:
        if not in_period(b):
            continue
        key = b.payment_status.value
        if key == PaymentStatus.PARTIAL.value:
            key = "deposit_paid"
        if key in breakdown:
            breakdown[key] += float(b.total or 0)
            counts[key] += 1
    payment_breakdown = {**breakdown, **{f"{k}_count": v for k, v in counts.items()}}

    # ---- upcoming confirmed jobs ------------------------------------------
    now = utcnow()
    upcoming = sorted(
        (b for b in bookings if b.status == BookingStatus.CONFIRMED and b.start_at >= now),
        key=lambda b: b.start_at,
    )[:50]
    upcoming_revenue = [
        {
            "booking_id": b.id,
            "reference": b.reference,
            "customer_name": b.customer_name,
            "package_name": b.package_name,
            "event_date": b.event_date.isoformat(),
            "total": float(b.total or 0),
            "payment_status": b.payment_status.value,
            "balance_due": float(b.balance_due or 0),
        }
        for b in upcoming
    ]

    return {
        "summary": summary,
        "revenue_by_day": revenue_by_day,
        "revenue_by_week": revenue_by_week,
        "revenue_by_month": revenue_by_month,
        "revenue_by_package": revenue_by_package,
        "payment_breakdown": payment_breakdown,
        "upcoming_revenue": upcoming_revenue,
    }
