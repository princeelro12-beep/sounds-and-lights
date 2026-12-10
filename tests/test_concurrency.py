"""Concurrent booking protection: BEGIN IMMEDIATE serializes competing writers."""

from __future__ import annotations

from datetime import date, time
import threading

from app.core.database import session_scope
from app.services.booking_service import create_booking
from app.services.catalog_service import get_package
from app.schemas.booking import BookingCreate


def _data(email: str) -> BookingCreate:
    return BookingCreate(
        package_slug="major-concert-setup",
        event_date=date(2026, 12, 20),
        start_time=time(18, 0),
        end_time=time(22, 0),
        timezone="America/New_York",
        event_type="concert",
        guest_count=800,
        venue_name="Arena",
        venue_address=None,
        venue_notes=None,
        customer_name="Concurrent User",
        customer_email=email,
        customer_phone=None,
        customer_notes=None,
        add_ons=[],
        extras=[],
        promo_code=None,
        source="web",
        chat_session_id=None,
    )


def test_concurrent_bookings_same_window_one_wins(client):
    """major-concert-setup needs 4x d&b M4 (stock 4); only one booking fits."""
    results = {"success": 0, "conflict": 0}
    lock = threading.Lock()

    def worker(email: str):
        try:
            with session_scope() as session:
                create_booking(session, _data(email))
                session.commit()
            with lock:
                results["success"] += 1
        except Exception:
            with lock:
                results["conflict"] += 1

    threads = [threading.Thread(target=worker, args=(f"user{i}@example.com",)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results["success"] == 1, results
    assert results["conflict"] == 5, results
