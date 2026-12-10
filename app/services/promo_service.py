"""Promo code resolution."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.promo import PromoCode


def normalize_code(code: str) -> str:
    return code.upper().strip()


def get_promo(session: Session, code: str) -> PromoCode | None:
    statement = select(PromoCode).where(PromoCode.code == normalize_code(code))
    return session.execute(statement).scalars().first()


def _invalid(reason: str | None) -> dict:
    return {"valid": False, "discount": Decimal("0"), "reason": reason, "promo": None}


def resolve_promo(session: Session, code: str | None, subtotal: Decimal) -> dict:
    if not code or not code.strip():
        return _invalid(None)

    promo = get_promo(session, code)
    if promo is None:
        return _invalid("We couldn't find that promo code")
    if not promo.is_active:
        return _invalid("This promo code is no longer active")

    today = date.today()
    if promo.valid_from is not None and today < promo.valid_from:
        return _invalid(f"This promo code starts on {promo.valid_from:%b %d, %Y}")
    if promo.valid_to is not None and today > promo.valid_to:
        return _invalid("This promo code has expired")
    if promo.max_uses is not None and promo.uses_count >= promo.max_uses:
        return _invalid("This promo code has reached its usage limit")
    if subtotal < promo.min_subtotal:
        return _invalid(f"Spend at least {settings.format_money(promo.min_subtotal)} to use this code")

    if promo.discount_type.value == "percent":
        discount = (subtotal * promo.value / Decimal("100")).quantize(Decimal("0.01"))
    else:
        discount = Decimal(promo.value)

    return {"valid": True, "discount": discount, "reason": None, "promo": promo}


def record_promo_use(session: Session, promo: PromoCode) -> None:
    """Increment ``uses_count`` for an applied promo code (idempotent per call)."""
    promo.uses_count = (promo.uses_count or 0) + 1
    session.add(promo)
