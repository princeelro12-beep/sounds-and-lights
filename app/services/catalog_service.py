"""Catalog data access."""

from __future__ import annotations

from typing import Sequence

from app.models.enums import EquipmentCategory
from app.models.equipment import Equipment
from app.models.package import Package, PackageItem
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload


def list_equipment(
    session: Session,
    *,
    category: EquipmentCategory | None = None,
    is_active: bool = True,
    addons_only: bool | None = None,
) -> Sequence[Equipment]:
    statement = select(Equipment)
    if category is not None:
        statement = statement.where(Equipment.category == category)
    statement = statement.where(Equipment.is_active == is_active)
    if addons_only is not None:
        statement = statement.where(Equipment.is_addon == addons_only)
    statement = statement.order_by(Equipment.category, Equipment.name)
    return session.scalars(statement).all()


def list_packages(
    session: Session,
    *,
    category=None,
    featured: bool | None = None,
    active_only: bool = True,
) -> Sequence[Package]:
    statement = select(Package).options(selectinload(Package.items).selectinload(PackageItem.equipment))
    if category is not None:
        statement = statement.where(Package.category == category)
    if featured is not None:
        statement = statement.where(Package.is_featured == featured)
    if active_only:
        statement = statement.where(Package.is_active == True)  # noqa: E712
    statement = statement.order_by(Package.sort_order, Package.name)
    return session.scalars(statement).all()


def get_package(session: Session, slug: str) -> Package | None:
    statement = (
        select(Package)
        .options(selectinload(Package.items).selectinload(PackageItem.equipment))
        .where(Package.slug == slug)
        .where(Package.is_active == True)  # noqa: E712
    )
    return session.execute(statement).scalars().first()


def get_package_by_id(session: Session, package_id: int) -> Package | None:
    return session.get(Package, package_id)


def get_equipment(session: Session, slug: str) -> Equipment | None:
    return session.execute(select(Equipment).where(Equipment.slug == slug)).scalars().first()


def package_component_requirements(session: Session, package: Package) -> list[dict]:
    """Expand a package into [(equipment_id, quantity), ...]."""
    return [{"equipment_id": item.equipment_id, "quantity": item.quantity} for item in package.items]
