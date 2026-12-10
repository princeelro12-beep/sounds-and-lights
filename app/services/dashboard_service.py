"""Read-only aggregates for the admin and customer dashboards."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time_utils import to_local, utcnow
from app.models.booking import Booking
from app.models.customer import CustomerUser
from app.models.enums import BookingStatus, PaymentStatus
from app.models.equipment import Equipment

EARNING = (BookingStatus.CONFIRMED, BookingStatus.COMPLETED)


def admin_stats(db: Session) -> dict:
    now = utcnow()
    month_start = to_local(now).date().replace(day=1)

    def count(*where) -> int:
        return int(db.scalar(select(func.count(Booking.id)).where(*where)) or 0)

    revenue = db.scalar(
        select(func.coalesce(func.sum(Booking.total), 0)).where(
            Booking.status.in_(EARNING), Booking.event_date >= month_start
        )
    )
    return {
        "total_bookings": count(),
        "pending_bookings": count(Booking.status == BookingStatus.PENDING),
        "confirmed_bookings": count(Booking.status == BookingStatus.CONFIRMED),
        "upcoming_events_7d": count(
            Booking.status.in_((BookingStatus.PENDING, BookingStatus.CONFIRMED)),
            Booking.start_at >= now,
            Booking.start_at < now + timedelta(days=7),
        ),
        "revenue_month_to_date": float(revenue or 0),
        "active_inventory_items": int(
            db.scalar(select(func.count(Equipment.id)).where(Equipment.is_active == True)) or 0  # noqa: E712
        ),
    }


def admin_overview(db: Session) -> dict:
    """Stats plus the short lists shown on the admin dashboard."""
    now = utcnow()
    stats = admin_stats(db)
    stats["total_customers"] = int(db.scalar(select(func.count(CustomerUser.id))) or 0)
    stats["outstanding_balance"] = float(
        db.scalar(
            select(func.coalesce(func.sum(Booking.balance_due), 0)).where(
                Booking.status.in_((BookingStatus.PENDING, BookingStatus.CONFIRMED)),
                Booking.payment_status.notin_((PaymentStatus.PAID, PaymentStatus.REFUNDED)),
            )
        )
        or 0
    )
    pending = (
        db.execute(
            select(Booking).where(Booking.status == BookingStatus.PENDING).order_by(Booking.start_at).limit(8)
        )
        .scalars()
        .all()
    )
    upcoming = (
        db.execute(
            select(Booking)
            .where(Booking.status == BookingStatus.CONFIRMED, Booking.start_at >= now)
            .order_by(Booking.start_at)
            .limit(6)
        )
        .scalars()
        .all()
    )
    return {"stats": stats, "pending": pending, "upcoming": upcoming}


BALANCE_REMINDER_DAYS = 14


def customer_home(bookings: list[Booking], *, unread_messages: int = 0) -> dict:
    """Everything the customer dashboard shows, including a prioritised to-do list.

    Action priorities: 0 = urgent (overdue), 1 = needs the customer, 2 = coming up,
    3 = informational (we're working on it).
    """
    from app.core.config import settings
    from app.core.time_utils import format_date_long, format_local

    money = settings.format_money
    now = utcnow()
    summary = customer_summary(bookings)
    actions: list[dict] = []
    for b in summary["upcoming"]:
        days = (b.event_date - to_local(now, b.timezone).date()).days
        url = f"/customer/booking/{b.id}"
        if b.status == BookingStatus.PENDING:
            actions.append({
                "priority": 3, "tone": "info", "icon": "clock",
                "title": f"We're reviewing your {b.package_name} request",
                "text": (f"Your equipment is held until {format_local(b.hold_expires_at, b.timezone)}."
                         if b.hold_expires_at else "We'll confirm it shortly."),
                "href": url, "cta": "View request",
            })
        elif b.payment_status == PaymentStatus.OVERDUE:
            actions.append({
                "priority": 0, "tone": "danger", "icon": "alert",
                "title": f"Payment overdue for {b.package_name}",
                "text": (
                    f"{money(b.balance_due)} is past due. "
                    f"Please settle it to keep your {format_date_long(b.event_date)} booking."
                ),
                "href": "/customer/payments", "cta": "How to pay",
            })
        elif b.payment_status == PaymentStatus.UNPAID:
            actions.append({
                "priority": 1, "tone": "warning", "icon": "wallet",
                "title": f"Pay your {money(b.deposit_amount)} deposit",
                "text": f"This secures your {b.package_name} on {format_date_long(b.event_date)}.",
                "href": "/customer/payments", "cta": "How to pay",
            })
        elif (b.balance_due or 0) > 0 and b.payment_status != PaymentStatus.PAID and days <= BALANCE_REMINDER_DAYS:
            actions.append({
                "priority": 2, "tone": "warning", "icon": "wallet",
                "title": f"Balance of {money(b.balance_due)} due soon",
                "text": f"Please pay before your event on {format_date_long(b.event_date)}"
                        f" ({'today' if days == 0 else f'in {days} day' + ('' if days == 1 else 's')}).",
                "href": "/customer/payments", "cta": "How to pay",
            })
    if unread_messages:
        actions.append({
            "priority": 1, "tone": "info", "icon": "message",
            "title": f"{unread_messages} new message{'' if unread_messages == 1 else 's'} from our team",
            "text": "Read and reply in Messages.",
            "href": "/customer/messages", "cta": "Open messages",
        })
    actions.sort(key=lambda a: a["priority"])

    # Past events the customer can book again (most recent first, one per package).
    rebook, seen = [], set()
    for b in sorted(bookings, key=lambda x: x.start_at, reverse=True):
        if b.status == BookingStatus.COMPLETED and b.package and b.package.is_active and b.package_id not in seen:
            seen.add(b.package_id)
            rebook.append(b)
    next_event = summary["next_event"]
    return {
        **summary,
        "actions": actions,
        "needs_attention": sum(1 for a in actions if a["priority"] <= 2),
        "rebook": rebook[:3],
        "unread_messages": unread_messages,
        "next_days": (next_event.event_date - to_local(now, next_event.timezone).date()).days if next_event else None,
    }


def customer_summary(bookings: list[Booking]) -> dict:
    now = utcnow()
    active = [b for b in bookings if b.status in (BookingStatus.PENDING, BookingStatus.CONFIRMED)]
    upcoming = sorted((b for b in active if b.start_at >= now), key=lambda b: b.start_at)
    balance = sum(
        (b.balance_due or Decimal("0"))
        for b in active
        if b.payment_status not in (PaymentStatus.PAID, PaymentStatus.REFUNDED)
    )
    return {
        "total": len(bookings),
        "upcoming": upcoming,
        "pending_count": sum(1 for b in bookings if b.status == BookingStatus.PENDING),
        "confirmed_count": sum(1 for b in upcoming if b.status == BookingStatus.CONFIRMED),
        "balance_due": balance,
        "next_event": upcoming[0] if upcoming else None,
    }
