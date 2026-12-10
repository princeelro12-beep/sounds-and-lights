"""Pending-booking expiration and equipment release."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.database import session_scope
from app.core.time_utils import utcnow
from app.models.booking import Booking, BookingEquipment, BookingStatus
from app.models.enums import HOLDING_STATUSES
from app.services.availability_service import check_availability
from app.services.booking_service import expire_pending_bookings
from app.services.catalog_service import get_package, package_component_requirements


def _make_pending_booking(session, pkg, ref, start_utc, end_utc, hold_start, hold_end, expires_at):
    b = Booking(
        reference=ref,
        customer_name="Pending User",
        customer_email="pending@example.com",
        package_id=pkg.id,
        package_name=pkg.name,
        package_price=pkg.base_price,
        event_date=start_utc.date(),
        start_time=start_utc.time(),
        end_time=end_utc.time(),
        timezone="America/New_York",
        start_at=start_utc,
        end_at=end_utc,
        hold_start_at=hold_start,
        hold_end_at=hold_end,
        status=BookingStatus.PENDING,
        guest_count=50,
        subtotal=pkg.base_price,
        total=pkg.base_price,
        hold_expires_at=expires_at,
    )
    session.add(b)
    session.flush()
    for req in package_component_requirements(session, pkg):
        session.add(
            BookingEquipment(
                booking_id=b.id,
                equipment_id=req["equipment_id"],
                quantity=req["quantity"],
                start_at=hold_start,
                end_at=hold_end,
            )
        )
    session.commit()
    return b


def test_expire_pending_booking_releases_equipment(client):
    from app.core.time_utils import resolve_window

    with session_scope() as session:
        pkg = get_package(session, "major-concert-setup")
        start, end = resolve_window("2026-12-20", "18:00", "22:00")
        hs, he = start - timedelta(minutes=pkg.setup_minutes), end + timedelta(minutes=pkg.teardown_minutes)
        _make_pending_booking(session, pkg, "FDP-EXPIRE", start, end, hs, he, expires_at=utcnow() - timedelta(hours=1))

        # while pending, the gear is held -> unavailable
        before = check_availability(session, package_id=pkg.id, start_at=start, end_at=end)
        assert before["available"] is False

        expired = expire_pending_bookings(session)
        assert expired == 1

        # after expiry, gear released -> available again
        after = check_availability(session, package_id=pkg.id, start_at=start, end_at=end)
        assert after["available"] is True

        booking = session.get(Booking, 1)
        assert booking.status == BookingStatus.CANCELLED


def test_expire_pending_booking_skips_future_holds(client):
    from app.core.time_utils import resolve_window

    with session_scope() as session:
        pkg = get_package(session, "acoustic-set")
        start, end = resolve_window("2026-12-20", "18:00", "22:00")
        hs, he = start - timedelta(minutes=pkg.setup_minutes), end + timedelta(minutes=pkg.teardown_minutes)
        _make_pending_booking(session, pkg, "FDP-KEEP", start, end, hs, he, expires_at=utcnow() + timedelta(hours=24))

        expired = expire_pending_bookings(session)
        assert expired == 0

        booking = session.get(Booking, 1)
        assert booking.status == BookingStatus.PENDING


def test_expire_only_affects_pending(client):
    from app.core.time_utils import resolve_window

    with session_scope() as session:
        pkg = get_package(session, "acoustic-set")
        start, end = resolve_window("2026-12-20", "18:00", "22:00")
        hs, he = start - timedelta(minutes=pkg.setup_minutes), end + timedelta(minutes=pkg.teardown_minutes)
        # confirmed booking far in the past should NOT be touched
        b = Booking(
            reference="FDP-CONF",
            customer_name="Confirmed",
            customer_email="c@example.com",
            package_id=pkg.id,
            package_name=pkg.name,
            package_price=pkg.base_price,
            event_date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            timezone="America/New_York",
            start_at=start,
            end_at=end,
            hold_start_at=hs,
            hold_end_at=he,
            status=BookingStatus.CONFIRMED,
            guest_count=50,
            subtotal=pkg.base_price,
            total=pkg.base_price,
            hold_expires_at=utcnow() - timedelta(hours=1),
        )
        session.add(b)
        session.commit()

        expired = expire_pending_bookings(session)
        assert expired == 0

        booking = session.get(Booking, 1)
        assert booking.status == BookingStatus.CONFIRMED
