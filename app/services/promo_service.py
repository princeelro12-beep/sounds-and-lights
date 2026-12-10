"""Promo code resolution."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.models.promo import PromoCode
from sqlalchemy import select
from sqlalchemy.orm import Session


def get_promo(session: Session, code: str) -> PromoCode | None:
    statement = select(PromoCode).where(PromoCode.code == code.upper().strip())
    return session.execute(statement).scalars().first()


def resolve_promo(session: Session, code: str | None, subtotal: Decimal) -> dict:
    if not code:
        return {"valid": False, "discount": Decimal("0"), "reason": None}

    promo = get_promo(session, code)
    if promo is None:
        return {
            "valid": False,
            "discount": Decimal("0"),
            "reason": "Unknown promo code",
        }

    if not promo.is_active:
        return {
            "valid": False,
            "discount": Decimal("0"),
            "reason": "Promo code is inactive",
        }

    today = date.today()
    if promo.valid_from is not None and today < promo.valid_from:
        return {
            "valid": False,
            "discount": Decimal("0"),
            "reason": "Promo code not yet valid",
        }
    if promo.valid_to is not None and today > promo.valid_to:
        return {
            "valid": False,
            "discount": Decimal("0"),
            "reason": "Promo code has expired",
        }

    if promo.max_uses is not None and promo.uses_count >= promo.max_uses:
        return {
            "valid": False,
            "discount": Decimal("0"),
            "reason": "Promo code usage limit reached",
        }

    if subtotal < promo.min_subtotal:
        return {
            "valid": False,
            "discount": Decimal("0"),
            "reason": f"Minimum subtotal of {promo.min_subtotal} required",
        }

    if promo.discount_type.value == "percent":
        discount = (subtotal * promo.value / Decimal("100")).quantize(Decimal("0.01"))
    else:
        discount = promo.value

    return {"valid": True, "discount": discount, "reason": None, "promo": promo}


def record_promo_use(session: Session, promo: PromoCode) -> None:
    """Increment ``uses_count`` for an applied promo code (idempotent per call)."""
    promo.uses_count = (promo.uses_count or 0) + 1
    session.add(promo)
