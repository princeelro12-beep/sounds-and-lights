"""Promo code max-uses enforcement and uses_count increment."""

from __future__ import annotations

from datetime import time
from decimal import Decimal

import pytest
from helpers import FUTURE_DATE
from sqlalchemy import select

from app.core.database import session_scope
from app.core.errors import ValidationError
from app.models.enums import DiscountType
from app.models.promo import PromoCode
from app.schemas.booking import BookingCreate
from app.services.booking_service import create_booking
from app.services.promo_service import get_promo, record_promo_use, resolve_promo


def _booking_data():
    """Return booking data using wedding-package (meets WELCOME10 min_subtotal=500)."""
    return BookingCreate(
        package_slug="wedding-package",
        event_date=FUTURE_DATE,
        start_time=time(18, 0),
        end_time=time(22, 0),
        timezone="America/New_York",
        event_type="wedding",
        guest_count=100,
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


def _test_promo(session, code="TESTMAX", max_uses=1):
    """Create or get a test promo with min_subtotal=0."""
    promo = session.scalar(select(PromoCode).where(PromoCode.code == code))
    if promo is None:
        promo = PromoCode(
            code=code,
            description="Test promo",
            discount_type=DiscountType.PERCENT,
            value=Decimal("10.00"),
            min_subtotal=Decimal("0.00"),
            max_uses=max_uses,
            uses_count=0,
            is_active=True,
        )
        session.add(promo)
        session.commit()
    return promo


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
        # Use a dedicated test promo with min_subtotal=0 to avoid threshold issues
        promo = _test_promo(session, "TESTMAX1", max_uses=1)
        promo.max_uses = 1
        promo.uses_count = 0
        session.add(promo)
        session.commit()

        # first booking uses the single allowed use
        data = _booking_data()
        data.promo_code = "TESTMAX1"
        create_booking(session, data)
        session.commit()

        session.expire_all()
        promo = get_promo(session, "TESTMAX1")
        assert promo.uses_count == 1

        # resolve_promo now reports usage limit reached
        resolved = resolve_promo(session, "TESTMAX1", Decimal("1000"))
        assert resolved["valid"] is False
        assert "usage limit" in resolved["reason"]

        # a second booking with the exhausted code is refused with a clear reason
        # (rather than silently charging full price)
        data2 = _booking_data()
        data2.customer_email = "promo2@example.com"
        data2.promo_code = "TESTMAX1"
        with pytest.raises(ValidationError, match="usage limit"):
            create_booking(session, data2)
        session.rollback()

        # without the code the booking goes through at full price
        data2.promo_code = None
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
