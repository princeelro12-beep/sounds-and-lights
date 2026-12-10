"""Reservation engine: collision detection and availability.

The overlap rule uses half-open hold windows
``[hold_start_at, hold_end_at)`` so back-to-back bookings (one ends exactly
when the next begins) never collide.  Inventory is held for the *setup +
event + teardown* window, not just the event window.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time_utils import ensure_aware, resolve_window
from app.models.booking import Booking, BookingEquipment
from app.models.enums import HOLDING_STATUSES
from app.models.equipment import Equipment
from app.models.package import Package
from app.services.catalog_service import get_package, get_package_by_id, list_packages

MAX_ALTERNATIVES = 3


def _holding_status_values() -> list[str]:
    return [s.value for s in HOLDING_STATUSES]


def merge_requirements(requirements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse requirements so each equipment id appears once (quantities summed).

    A package component that is *also* chosen as an add-on must be checked
    against stock as one combined quantity, and stored as one allocation row
    (``booking_equipment`` has a unique (booking, equipment) constraint).
    """
    totals: dict[int, int] = {}
    for req in requirements:
        equipment_id = int(req["equipment_id"])
        totals[equipment_id] = totals.get(equipment_id, 0) + int(req["quantity"])
    return [{"equipment_id": eid, "quantity": qty} for eid, qty in sorted(totals.items())]


def hold_window(package: Package, start_at: datetime, end_at: datetime) -> tuple[datetime, datetime]:
    """Event window widened by the package's setup and teardown buffers."""
    return (
        ensure_aware(start_at) - timedelta(minutes=package.setup_minutes or 0),
        ensure_aware(end_at) + timedelta(minutes=package.teardown_minutes or 0),
    )


def _overlap_predicates(hold_start: datetime, hold_end: datetime):
    return [
        BookingEquipment.start_at < hold_end,
        BookingEquipment.end_at > hold_start,
    ]


def _allocated_by_equipment(
    session: Session,
    equipment_ids: list[int],
    hold_start: datetime,
    hold_end: datetime,
    exclude_booking_id: int | None = None,
) -> dict[int, int]:
    if not equipment_ids:
        return {}
    statement = (
        select(
            BookingEquipment.equipment_id,
            func.coalesce(func.sum(BookingEquipment.quantity), 0).label("allocated"),
        )
        .join(Booking, Booking.id == BookingEquipment.booking_id)
        .where(BookingEquipment.equipment_id.in_(equipment_ids))
        .where(*_overlap_predicates(hold_start, hold_end))
        .where(Booking.status.in_(_holding_status_values()))
    )
    if exclude_booking_id is not None:
        statement = statement.where(Booking.id != exclude_booking_id)
    statement = statement.group_by(BookingEquipment.equipment_id)
    return {row[0]: int(row[1]) for row in session.execute(statement).all()}


def _conflicting_references(
    session: Session,
    equipment_ids: list[int],
    hold_start: datetime,
    hold_end: datetime,
    exclude_booking_id: int | None = None,
) -> dict[int, list[str]]:
    if not equipment_ids:
        return {}
    statement = (
        select(BookingEquipment.equipment_id, Booking.reference)
        .join(Booking, Booking.id == BookingEquipment.booking_id)
        .where(BookingEquipment.equipment_id.in_(equipment_ids))
        .where(*_overlap_predicates(hold_start, hold_end))
        .where(Booking.status.in_(_holding_status_values()))
    )
    if exclude_booking_id is not None:
        statement = statement.where(Booking.id != exclude_booking_id)
    statement = statement.distinct()
    out: dict[int, list[str]] = {}
    for equipment_id, reference in session.execute(statement).all():
        out.setdefault(equipment_id, []).append(reference)
    return out


def find_shortfalls(
    session: Session,
    requirements: list[dict[str, Any]],
    hold_start: datetime,
    hold_end: datetime,
    exclude_booking_id: int | None = None,
) -> list[dict[str, Any]]:
    """Return one entry per equipment whose free stock is below the requirement.

    ``requirements`` must already be merged (one row per equipment id).
    """
    if not requirements:
        return []
    hold_start = ensure_aware(hold_start)
    hold_end = ensure_aware(hold_end)
    equipment_ids = [r["equipment_id"] for r in requirements]
    allocated = _allocated_by_equipment(session, equipment_ids, hold_start, hold_end, exclude_booking_id)
    conflicting = _conflicting_references(session, equipment_ids, hold_start, hold_end, exclude_booking_id)

    conflicts: list[dict[str, Any]] = []
    for req in requirements:
        equipment = session.get(Equipment, req["equipment_id"])
        if equipment is None:
            continue
        required = int(req["quantity"])
        used = int(allocated.get(equipment.id, 0))
        left = int(equipment.stock_quantity) - used
        if left < required:
            conflicts.append(
                {
                    "equipment_id": equipment.id,
                    "name": equipment.name,
                    "required_quantity": required,
                    "available_quantity": max(0, left),
                    "conflicting_bookings": conflicting.get(equipment.id, []),
                }
            )
    return conflicts


def _check_availability_raw(
    session: Session,
    package: Package,
    start_at: datetime,
    end_at: datetime,
    exclude_booking_id: int | None = None,
) -> dict[str, Any]:
    start_utc = ensure_aware(start_at)
    end_utc = ensure_aware(end_at)
    if end_utc <= start_utc:
        raise ValidationError("End time must be after start time")

    hold_start, hold_end = hold_window(package, start_utc, end_utc)
    requirements = merge_requirements(
        [{"equipment_id": item.equipment_id, "quantity": item.quantity} for item in package.items]
    )
    conflicts = find_shortfalls(session, requirements, hold_start, hold_end, exclude_booking_id)
    return {
        "available": not conflicts,
        "conflicts": conflicts,
        "hold_start_at": hold_start.isoformat(),
        "hold_end_at": hold_end.isoformat(),
    }


def check_availability(
    session: Session,
    *,
    package_slug: str | None = None,
    package_id: int | None = None,
    start_at: datetime,
    end_at: datetime,
    exclude_booking_id: int | None = None,
) -> dict[str, Any]:
    package: Package | None = None
    if package_slug is not None:
        package = get_package(session, package_slug)
    elif package_id is not None:
        package = get_package_by_id(session, package_id)
    else:
        raise NotFoundError("No package specified")

    if package is None:
        raise NotFoundError(f"Package not found: {package_slug or package_id}")

    result = _check_availability_raw(session, package, start_at, end_at, exclude_booking_id)

    alternatives: list[dict[str, Any]] = []
    if not result["available"]:
        for alt in list_packages(session, active_only=True):
            if alt.id == package.id:
                continue
            if _check_availability_raw(session, alt, start_at, end_at, exclude_booking_id)["available"]:
                alternatives.append(
                    {
                        "id": alt.id,
                        "name": alt.name,
                        "slug": alt.slug,
                        "category": alt.category.value if hasattr(alt.category, "value") else alt.category,
                        "base_price": alt.base_price,
                    }
                )
            if len(alternatives) >= MAX_ALTERNATIVES:
                break
    result["alternatives"] = alternatives
    return result


def check_package_availability_by_window(
    session: Session,
    *,
    package_slug: str,
    event_date: str | date,
    start_time: str | time,
    end_time: str | time,
    timezone: str | None = None,
    exclude_booking_id: int | None = None,
) -> dict[str, Any]:
    """Customer-facing entry point: local date/time -> UTC hold window."""
    try:
        start_utc, end_utc = resolve_window(event_date, start_time, end_time, timezone)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Please provide a valid event date, start time and end time") from exc
    return check_availability(
        session,
        package_slug=package_slug,
        start_at=start_utc,
        end_at=end_utc,
        exclude_booking_id=exclude_booking_id,
    )


def assert_available_within_transaction(
    session: Session,
    hold_start_at: datetime,
    hold_end_at: datetime,
    requirements: list[dict[str, Any]],
    exclude_booking_id: int | None = None,
) -> None:
    """Re-check availability for a *hold* window while holding the write lock.

    Raises :class:`ConflictError` if any component is over-allocated.  The
    caller must already hold SQLite's ``BEGIN IMMEDIATE`` write lock (or
    PostgreSQL/MySQL ``FOR UPDATE`` row locks) and must pass the hold window
    (event window plus setup/teardown buffers), not the bare event window.
    """
    conflicts = find_shortfalls(
        session, merge_requirements(requirements), hold_start_at, hold_end_at, exclude_booking_id
    )
    if conflicts:
        raise ConflictError(
            "Some requested equipment is already booked for this time. Try another date, time or package.",
            details={"conflicts": conflicts},
        )
