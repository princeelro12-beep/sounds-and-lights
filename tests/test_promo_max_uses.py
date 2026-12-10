"""Promo code max-uses enforcement and uses_count increment."""

from __future__ import annotations

from decimal import Decimal

from app.core.database import session_scope
from app.services.booking_service import create_booking
from app.services.catalog_service import get_package
from app.services.pricing_service import compute_quote
from app.services.promo_service import resolve_promo, record_promo_use, get_promo
from app.schemas.booking import BookingCreate
from datetime import date, time


def _booking_data():
    return BookingCreate(
        package_slug="acoustic-set",
        event_date=date(2026, 12, 20),
        start_time=time(18, 0),
        end_time=time(22, 0),
        timezone="America/New_York",
        event_type="other",
        guest_count=50,
        venue_name="Hall",
        venue_address=None,
        venue_notes=None,
        customer_name="Promo User",
        customer_email="promo@example.com",
        customer_phone=None,
        customer_notes=None,
        add_ons=[],
        extras=[],
        promo_code=None,
        source="web",
        chat_session_id=None,
    )


def test_uses_count_incremented_on_booking(client):
    with session_scope() as session:
        promo = get_promo(session, "WELCOME10")
        before = promo.uses_count

        data = _booking_data()
        data.promo_code = "WELCOME10"
        booking = create_booking(session, data)
        session.commit()

        session.expire_all()
        promo = get_promo(session, "WELCOME10")
        assert promo.uses_count == before + 1
        assert booking.discount > 0


def test_promo_max_uses_enforced(client):
    with session_scope() as session:
        promo = get_promo(session, "WELCOME10")
        promo.max_uses = 1
        promo.uses_count = 0
        session.add(promo)
        session.commit()

        # first booking uses the single allowed use
        data = _booking_data()
        data.promo_code = "WELCOME10"
        b1 = create_booking(session, data)
        session.commit()

        session.expire_all()
        promo = get_promo(session, "WELCOME10")
        assert promo.uses_count == 1

        # resolve_promo now reports usage limit reached
        resolved = resolve_promo(session, "WELCOME10", Decimal("1000"))
        assert resolved["valid"] is False
        assert resolved["reason"] == "Promo code usage limit reached"

        # second booking no longer receives the discount
        data2 = _booking_data()
        data2.customer_email = "promo2@example.com"
        data2.promo_code = "WELCOME10"
        b2 = create_booking(session, data2)
        session.commit()
        assert b2.discount == Decimal("0")


def test_record_promo_use_increments():
    with session_scope() as session:
        promo = get_promo(session, "FESTIVAL20")
        before = promo.uses_count
        record_promo_use(session, promo)
        session.commit()
        session.expire_all()
        promo = get_promo(session, "FESTIVAL20")
        assert promo.uses_count == before + 1
