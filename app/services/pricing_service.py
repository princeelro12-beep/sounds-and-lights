"""Server-side quote math.  Prices are *never* trusted from the client."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from app.core.config import settings
from app.models.equipment import Equipment
from app.models.package import Package
from app.services.promo_service import resolve_promo
from sqlalchemy.orm import Session


def _money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def package_price(package: Package, guest_count: int | None) -> Decimal:
    guests = max(0, guest_count or 0)
    if package.pricing_model.value == "per_guest":
        billable = max(0, guests - package.min_guests)
        return _money(package.base_price + billable * package.per_guest_price)
    return _money(package.base_price)


def extras_total(
    session: Session,
    add_on_selections: list[dict],
    extra_selections: list[dict],
) -> Decimal:
    total = Decimal("0")
    for selection in add_on_selections or []:
        equipment = session.get(Equipment, selection["equipment_id"])
        if equipment is None:
            continue
        unit = equipment.addon_price if equipment.is_addon else equipment.unit_price
        total += _money(unit) * int(selection.get("quantity", 1))
    for selection in extra_selections or []:
        total += _money(selection["unit_price"]) * Decimal(selection.get("quantity", 1))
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

    subtotal = package_price_amount + extras + technicians + delivery

    discount = Decimal("0")
    promo_note = ""
    if promo_code:
        resolved = resolve_promo(session, promo_code, subtotal)
        if resolved["valid"]:
            discount = resolved["discount"]
            promo_note = resolved.get("note", "")
        else:
            promo_note = resolved.get("reason", "")

    taxable = subtotal - discount
    tax_amount = _money(taxable * Decimal(str(settings.tax_rate)))
    total = _money(subtotal - discount + tax_amount)

    deposit_rate = package.deposit_rate if package.deposit_rate is not None else Decimal(str(settings.deposit_rate))
    deposit_amount = _money(total * deposit_rate)
    balance_due = _money(total - deposit_amount)

    return {
        "package_price": package_price_amount,
        "extras_total": extras,
        "technician_total": technicians,
        "delivery_fee": delivery,
        "subtotal": subtotal,
        "discount": discount,
        "promo_code": promo_code,
        "promo_note": promo_note,
        "tax_rate": Decimal(str(settings.tax_rate)),
        "tax_amount": tax_amount,
        "total": total,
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
