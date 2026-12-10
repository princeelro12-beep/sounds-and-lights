"""Email notifications: console backend (SMTP not configured)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
import logging

from sqlalchemy import select

from app.core.database import session_scope
from app.models.booking import Booking, BookingStatus
from app.models.package import Package
from app.services.email_service import email_sender, send_booking_confirmation, send_booking_status_change


class _ListHandler(logging.Handler):
    def __init__(self, records):
        super().__init__()
        self.records = records

    def emit(self, record):
        self.records.append(self.format(record))


class _capture_logs:
    def __init__(self):
        self.records = []
        self.handler = None

    def __enter__(self):
        logger = logging.getLogger("app.services.email_service")
        self.handler = _ListHandler(self.records)
        logger.addHandler(self.handler)
        logger.setLevel(logging.INFO)
        return self.records

    def __exit__(self, *exc):
        logger = logging.getLogger("app.services.email_service")
        logger.removeHandler(self.handler)


def test_email_console_backend(client):
    with _capture_logs() as records:
        ok = email_sender.send(
            "alice@example.com", "Hello", text_body="plain body", html_body="<b>html</b>"
        )
    assert ok is True
    joined = "\n".join(records)
    assert "EMAIL (console backend)" in joined
    assert "alice@example.com" in joined
    assert "plain body" in joined


def _make_booking(session, reference, status):
    pkg = session.execute(select(Package)).scalars().first()
    booking = Booking(
        reference=reference,
        customer_name="Alice",
        customer_email="alice@example.com",
        package_id=pkg.id,
        package_name=pkg.name,
        package_price=pkg.base_price,
        event_date=dt.date(2026, 12, 20),
        start_time=dt.time(18, 0),
        end_time=dt.time(22, 0),
        timezone="America/New_York",
        start_at=dt.datetime(2026, 12, 20, 18, 0, tzinfo=dt.timezone.utc),
        end_at=dt.datetime(2026, 12, 20, 22, 0, tzinfo=dt.timezone.utc),
        hold_start_at=dt.datetime(2026, 12, 20, 17, 0, tzinfo=dt.timezone.utc),
        hold_end_at=dt.datetime(2026, 12, 20, 23, 0, tzinfo=dt.timezone.utc),
        status=status,
        guest_count=50,
        subtotal=pkg.base_price,
        total=pkg.base_price,
        deposit_amount=pkg.base_price * Decimal("0.3"),
    )
    session.add(booking)
    session.flush()
    return booking


def test_send_booking_confirmation(client):
    with session_scope() as session:
        booking = _make_booking(session, "FDP-EMAIL", BookingStatus.PENDING)
    ok = send_booking_confirmation("alice@example.com", booking)
    assert ok is True


def test_send_booking_status_change(client):
    with session_scope() as session:
        booking = _make_booking(session, "FDP-STATUS", BookingStatus.CONFIRMED)
    ok = send_booking_status_change("alice@example.com", booking, note="Approved by admin")
    assert ok is True
