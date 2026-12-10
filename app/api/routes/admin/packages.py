"""Admin package CRUD."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.models.admin import AdminUser
from app.models.booking import Booking
from app.models.enums import PackageCategory
from app.models.equipment import Equipment
from app.models.package import Package, PackageItem
from app.schemas.admin import PackageCreate, PackageItemCreate, PackageUpdate, slugify
from app.schemas.catalog import PackageDetail

router = APIRouter(prefix="/packages", tags=["admin-packages"])


def _load(db, package_id: int) -> Package:
    package = db.execute(
        select(Package)
        .options(selectinload(Package.items).selectinload(PackageItem.equipment))
        .where(Package.id == package_id)
    ).scalars().first()
    if package is None:
        raise NotFoundError("Package not found")
    return package


def _unique_slug(db, base: str) -> str:
    slug, n = base, 2
    while db.execute(select(Package.id).where(Package.slug == slug)).first():
        slug, n = f"{base}-{n}", n + 1
    return slug


def _replace_items(db, package: Package, items: list[PackageItemCreate]) -> None:
    for item in items:
        if db.get(Equipment, item.equipment_id) is None:
            raise ValidationError(f"Equipment #{item.equipment_id} does not exist")
    package.items.clear()
    db.flush()
    for item in items:
        package.items.append(PackageItem(equipment_id=item.equipment_id, quantity=item.quantity, note=item.note))


@router.get("", response_model=list[PackageDetail])
def list_admin_packages(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    category: PackageCategory | None = Query(None),
    active_only: bool = Query(False),
):
    statement = select(Package).options(selectinload(Package.items).selectinload(PackageItem.equipment))
    if category is not None:
        statement = statement.where(Package.category == category)
    if active_only:
        statement = statement.where(Package.is_active == True)  # noqa: E712
    return db.execute(statement.order_by(Package.sort_order, Package.name)).scalars().all()


@router.get("/{package_id}", response_model=PackageDetail)
def get_admin_package(package_id: int, db: SessionDep, admin: AdminUser = Depends(require_admin)):
    return _load(db, package_id)


@router.post("", status_code=201, response_model=PackageDetail)
def create_package(
    payload: PackageCreate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    if payload.slug:
        if db.execute(select(Package.id).where(Package.slug == payload.slug)).first():
            raise ConflictError(f"Another package already uses the slug '{payload.slug}'", details={"field": "slug"})
        slug = payload.slug
    else:
        slug = _unique_slug(db, slugify(payload.name))
    package = Package(**payload.model_dump(exclude={"items", "slug"}), slug=slug)
    db.add(package)
    db.flush()
    _replace_items(db, package, payload.items)
    db.commit()
    return _load(db, package.id)


@router.patch("/{package_id}", response_model=PackageDetail)
def update_package(
    package_id: int,
    payload: PackageUpdate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    package = _load(db, package_id)
    data = payload.model_dump(exclude_unset=True, exclude={"items"})
    for field, value in data.items():
        setattr(package, field, value)
    if package.max_guests is not None and package.max_guests < package.min_guests:
        raise ValidationError("Max guests must be greater than or equal to min guests")
    if payload.items is not None:
        _replace_items(db, package, payload.items)
    db.commit()
    return _load(db, package_id)


@router.delete("/{package_id}")
def delete_package(
    package_id: int,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    """Delete a package that was never booked; booked packages are deactivated instead."""
    package = _load(db, package_id)
    booked = db.scalar(select(func.count(Booking.id)).where(Booking.package_id == package_id)) or 0
    if booked:
        package.is_active = False
        db.commit()
        return {
            "deleted": False,
            "deactivated": True,
            "message": f"{package.name} has bookings, so it was hidden from the catalogue instead of deleted.",
        }
    db.delete(package)
    db.commit()
    return {"deleted": True, "deactivated": False, "message": f"{package.name} was deleted."}
