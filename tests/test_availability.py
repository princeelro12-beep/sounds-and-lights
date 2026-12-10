"""Reservation engine: collision detection and availability."""

from __future__ import annotations

from helpers import FUTURE_ISO

from datetime import timedelta

from app.core.time_utils import resolve_window
from app.models.booking import Booking, BookingEquipment
from app.models.enums import BookingStatus
from app.services.availability_service import check_availability
from app.services.catalog_service import get_package, package_component_requirements


def _hold_bounds(session, pkg, start_utc, end_utc):
    return (
        start_utc - timedelta(minutes=pkg.setup_minutes),
        end_utc + timedelta(minutes=pkg.teardown_minutes),
    )


def _make_confirmed_booking(session, pkg, ref, start_utc, end_utc, hold_start, hold_end):
    b = Booking(
        reference=ref,
        customer_name="Existing",
        customer_email="existing@example.com",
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
        status=BookingStatus.CONFIRMED,
        guest_count=50,
        subtotal=pkg.base_price,
        total=pkg.base_price,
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


def test_available_when_no_conflicts(client):
    from app.core.database import session_scope

    with session_scope() as session:
        pkg = get_package(session, "acoustic-set")
        start, end = resolve_window(FUTURE_ISO, "18:00", "22:00")
        result = check_availability(session, package_id=pkg.id, start_at=start, end_at=end)
        assert result["available"] is True
        assert result["conflicts"] == []


def test_conflict_on_overlap(client):
    """major-concert-setup needs 4x d&b M4; stock is 4, so one booking exhausts it."""
    from app.core.database import session_scope

    with session_scope() as session:
        pkg = get_package(session, "major-concert-setup")
        start, end = resolve_window(FUTURE_ISO, "18:00", "22:00")
        hs, he = _hold_bounds(session, pkg, start, end)
        _make_confirmed_booking(session, pkg, "FDP-EXISTNG", start, end, hs, he)

        result = check_availability(session, package_id=pkg.id, start_at=start, end_at=end)
        assert result["available"] is False
        assert len(result["conflicts"]) > 0


def test_back_to_back_is_not_a_conflict(client):
    from app.core.database import session_scope

    with session_scope() as session:
        pkg = get_package(session, "acoustic-set")
        s1, e1 = resolve_window(FUTURE_ISO, "14:00", "18:00")
        hs1, he1 = _hold_bounds(session, pkg, s1, e1)
        _make_confirmed_booking(session, pkg, "FDP-FIRST", s1, e1, hs1, he1)

        s2, e2 = resolve_window(FUTURE_ISO, "18:00", "22:00")
        result = check_availability(session, package_id=pkg.id, start_at=s2, end_at=e2)
        assert result["available"] is True


def test_cancelled_booking_releases_stock(client):
    from app.core.database import session_scope

    with session_scope() as session:
        pkg = get_package(session, "major-concert-setup")
        s1, e1 = resolve_window(FUTURE_ISO, "18:00", "22:00")
        hs1, he1 = _hold_bounds(session, pkg, s1, e1)
        b = Booking(
            reference="FDP-CANC",
            customer_name="Cancelled",
            customer_email="c@example.com",
            package_id=pkg.id,
            package_name=pkg.name,
            package_price=pkg.base_price,
            event_date=s1.date(),
            start_time=s1.time(),
            end_time=e1.time(),
            timezone="America/New_York",
            start_at=s1,
            end_at=e1,
            hold_start_at=hs1,
            hold_end_at=he1,
            status=BookingStatus.CANCELLED,
            guest_count=1000,
            subtotal=pkg.base_price,
            total=pkg.base_price,
        )
        session.add(b)
        session.flush()
        for req in package_component_requirements(session, pkg):
            session.add(
                BookingEquipment(
                    booking_id=b.id,
                    equipment_id=req["equipment_id"],
                    quantity=req["quantity"],
                    start_at=hs1,
                    end_at=he1,
                )
            )
        session.commit()

        result = check_availability(session, package_id=pkg.id, start_at=s1, end_at=e1)
        assert result["available"] is True


def test_setup_teardown_buffer_causes_conflict(client):
    from app.core.database import session_scope

    with session_scope() as session:
        pkg = get_package(session, "major-concert-setup")  # exhausts M4 stock
        s1, e1 = resolve_window(FUTURE_ISO, "18:00", "22:00")
        hs1, he1 = _hold_bounds(session, pkg, s1, e1)
        _make_confirmed_booking(session, pkg, "FDP-BUF", s1, e1, hs1, he1)

        # 22:30-00:30 -> hold starts 21:45, overlaps first hold (until 22:45)
        s2, e2 = resolve_window(FUTURE_ISO, "22:30", "00:30")
        result = check_availability(session, package_id=pkg.id, start_at=s2, end_at=e2)
        assert result["available"] is False
