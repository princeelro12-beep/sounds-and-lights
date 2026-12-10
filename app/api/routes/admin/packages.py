"""Admin package CRUD."""

from __future__ import annotations

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import ConflictError, NotFoundError
from app.models.admin import AdminUser
from app.models.enums import PackageCategory
from app.models.package import Package, PackageItem
from app.schemas.admin import PackageCreate, PackageUpdate
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

router = APIRouter(prefix="/packages", tags=["admin-packages"])


@router.get("")
def list_admin_packages(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    category: PackageCategory | None = Query(None),
    active_only: bool = Query(True),
):
    statement = select(Package)
    if category is not None:
        statement = statement.where(Package.category == category)
    if active_only:
        statement = statement.where(Package.is_active == True)  # noqa: E712
    statement = statement.order_by(Package.sort_order, Package.name)
    return db.execute(statement).scalars().all()


@router.post("", status_code=201)
def create_package(
    payload: PackageCreate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    existing = db.execute(select(Package).where(Package.slug == payload.slug)).scalars().first()
    if existing:
        raise ConflictError(f"Slug already exists: {payload.slug}")
    package = Package(
        name=payload.name,
        slug=payload.slug,
        tagline=payload.tagline,
        description=payload.description,
        category=payload.category,
        pricing_model=payload.pricing_model,
        base_price=payload.base_price,
        per_guest_price=payload.per_guest_price,
        min_guests=payload.min_guests,
        max_guests=payload.max_guests,
        setup_minutes=payload.setup_minutes,
        teardown_minutes=payload.teardown_minutes,
        delivery_base_fee=payload.delivery_base_fee,
        delivery_per_km=payload.delivery_per_km,
        deposit_rate=payload.deposit_rate,
        image_url=payload.image_url,
        is_featured=payload.is_featured,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    db.add(package)
    db.flush()
    for item in payload.items:
        db.add(
            PackageItem(
                package_id=package.id,
                equipment_id=item.equipment_id,
                quantity=item.quantity,
                note=item.note,
            )
        )
    db.commit()
    db.refresh(package)
    return package


@router.patch("/{package_id}")
def update_package(
    package_id: int,
    payload: PackageUpdate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    package = db.get(Package, package_id)
    if package is None:
        raise NotFoundError("Package not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(package, field, value)
    db.commit()
    db.refresh(package)
    return package


@router.delete("/{package_id}", status_code=204)
def delete_package(
    package_id: int,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    package = db.get(Package, package_id)
    if package is None:
        raise NotFoundError("Package not found")
    db.delete(package)
    db.commit()
    return None
