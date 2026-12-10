"""Server-side quote math.  Prices are *never* trusted from the client."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ValidationError
from app.models.equipment import Equipment
from app.models.package import Package
from app.services.promo_service import resolve_promo


def _money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def package_price(package: Package, guest_count: int | None) -> Decimal:
    guests = max(0, guest_count or 0)
    if package.pricing_model.value == "per_guest":
        billable = max(0, guests - package.min_guests)
        return _money(package.base_price + billable * package.per_guest_price)
    return _money(package.base_price)


def resolve_add_on(session: Session, equipment_id: int) -> Equipment:
    """Return a bookable add-on or raise a friendly validation error."""
    equipment = session.get(Equipment, equipment_id)
    if equipment is None or not equipment.is_active or not equipment.is_addon:
        raise ValidationError("One of the selected add-ons is no longer available. Please review your add-ons.")
    return equipment


def extras_total(
    session: Session,
    add_on_selections: list[dict],
    extra_selections: list[dict],
) -> Decimal:
    total = Decimal("0")
    for selection in add_on_selections or []:
        equipment = resolve_add_on(session, selection["equipment_id"])
        total += _money(equipment.addon_price) * int(selection.get("quantity", 1))
    for selection in extra_selections or []:
        total += _money(selection["unit_price"]) * Decimal(str(selection.get("quantity", 1)))
    return _money(total)


def technician_total(
    session: Session,
    package: Package,
    add_on_selections: list[dict],
) -> Decimal:
    """Crew hours priced against each item that lists a technician rate."""
    total = Decimal("0")
    for item in package.items:
        equipment = session.get(Equipment, item.equipment_id)
        if equipment and equipment.technician_hours > 0 and equipment.technician_rate > 0:
            total += equipment.technician_hours * equipment.technician_rate * item.quantity
    for selection in add_on_selections or []:
        equipment = session.get(Equipment, selection["equipment_id"])
        if equipment and equipment.technician_hours > 0 and equipment.technician_rate > 0:
            total += equipment.technician_hours * equipment.technician_rate * int(selection.get("quantity", 1))
    return _money(total)


def delivery_fee(package: Package, distance_km: float | int = 0) -> Decimal:
    return _money(package.delivery_base_fee + package.delivery_per_km * Decimal(str(distance_km)))


def deposit_rate_for(package: Package) -> Decimal:
    if package.deposit_rate is not None:
        return Decimal(str(package.deposit_rate))
    return Decimal(str(settings.deposit_rate))


def compute_quote(
    session: Session,
    *,
    package: Package,
    guest_count: int | None = None,
    add_on_selections: list[dict] | None = None,
    extra_selections: list[dict] | None = None,
    promo_code: str | None = None,
    distance_km: float | int = 0,
) -> dict:
    package_price_amount = package_price(package, guest_count)
    add_on_selections = add_on_selections or []
    extra_selections = extra_selections or []

    extras = extras_total(session, add_on_selections, extra_selections)
    technicians = technician_total(session, package, add_on_selections)
    delivery = delivery_fee(package, distance_km)

    subtotal = _money(package_price_amount + extras + technicians + delivery)

    discount = Decimal("0")
    promo = None
    promo_valid = False
    promo_message: str | None = None
    if promo_code:
        resolved = resolve_promo(session, promo_code, subtotal)
        if resolved["valid"]:
            promo = resolved["promo"]
            promo_valid = True
            # a fixed-amount promo can never push the order below zero
            discount = min(_money(resolved["discount"]), subtotal)
            promo_message = f"{promo.code} applied — you save {settings.format_money(discount)}"
        else:
            promo_message = resolved.get("reason") or "Promo code is not valid"

    taxable = subtotal - discount
    tax_rate = Decimal(str(settings.tax_rate))
    tax_amount = _money(taxable * tax_rate)
    total = _money(taxable + tax_amount)

    deposit_rate = deposit_rate_for(package)
    deposit_amount = _money(total * deposit_rate)
    balance_due = _money(total - deposit_amount)

    return {
        "package_price": package_price_amount,
        "extras_total": extras,
        "technician_total": technicians,
        "delivery_fee": delivery,
        "subtotal": subtotal,
        "discount": discount,
        "promo_code": promo.code if promo else (promo_code or None),
        "promo": promo,
        "promo_valid": promo_valid,
        "promo_message": promo_message,
        # kept for backwards compatibility with older callers
        "promo_note": promo_message or "",
        "tax_rate": tax_rate,
        "tax_amount": tax_amount,
        "total": total,
        "deposit_rate": deposit_rate,
        "deposit_amount": deposit_amount,
        "balance_due": balance_due,
        "guest_count": guest_count,
        "breakdown": {
            "package": str(package_price_amount),
            "extras": str(extras),
            "technicians": str(technicians),
            "delivery": str(delivery),
            "discount": str(discount),
            "tax": str(tax_amount),
        },
    }
