"""Admin equipment inventory CRUD."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import ConflictError, NotFoundError
from app.models.admin import AdminUser
from app.models.booking import BookingAddOn, BookingEquipment
from app.models.enums import EquipmentCategory
from app.models.equipment import Equipment
from app.models.package import PackageItem
from app.schemas.admin import EquipmentCreate, EquipmentUpdate, slugify
from app.schemas.catalog import EquipmentOut

router = APIRouter(prefix="/inventory", tags=["admin-inventory"])


def _unique_slug(db, base: str, exclude_id: int | None = None) -> str:
    slug, n = base, 2
    while True:
        stmt = select(Equipment.id).where(Equipment.slug == slug)
        if exclude_id is not None:
            stmt = stmt.where(Equipment.id != exclude_id)
        if db.execute(stmt).first() is None:
            return slug
        slug, n = f"{base}-{n}", n + 1


@router.get("", response_model=list[EquipmentOut])
def list_inventory(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    category: EquipmentCategory | None = Query(None),
    addons_only: bool | None = Query(None),
    active_only: bool = Query(False),
):
    statement = select(Equipment)
    if category is not None:
        statement = statement.where(Equipment.category == category)
    if addons_only is not None:
        statement = statement.where(Equipment.is_addon == addons_only)
    if active_only:
        statement = statement.where(Equipment.is_active == True)  # noqa: E712
    statement = statement.order_by(Equipment.category, Equipment.name)
    return db.execute(statement).scalars().all()


@router.post("", status_code=201, response_model=EquipmentOut)
def create_equipment(
    payload: EquipmentCreate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    data = payload.model_dump()
    requested = data.pop("slug", None)
    if requested:
        if db.execute(select(Equipment.id).where(Equipment.slug == requested)).first():
            raise ConflictError(f"Another item already uses the slug '{requested}'", details={"field": "slug"})
        data["slug"] = requested
    else:
        data["slug"] = _unique_slug(db, slugify(payload.name))
    item = Equipment(**data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{equipment_id}", response_model=EquipmentOut)
def update_equipment(
    equipment_id: int,
    payload: EquipmentUpdate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    item = db.get(Equipment, equipment_id)
    if item is None:
        raise NotFoundError("Equipment not found")
    data = payload.model_dump(exclude_unset=True)
    if data.get("slug"):
        taken = db.execute(
            select(Equipment.id).where(Equipment.slug == data["slug"], Equipment.id != equipment_id)
        ).first()
        if taken:
            raise ConflictError(f"Another item already uses the slug '{data['slug']}'", details={"field": "slug"})
    elif "slug" in data:
        data.pop("slug")
    for field, value in data.items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{equipment_id}")
def delete_equipment(
    equipment_id: int,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    """Delete unused equipment; equipment with history is deactivated instead."""
    item = db.get(Equipment, equipment_id)
    if item is None:
        raise NotFoundError("Equipment not found")
    in_use = sum(
        db.scalar(select(func.count()).select_from(model).where(model.equipment_id == equipment_id)) or 0
        for model in (PackageItem, BookingEquipment, BookingAddOn)
    )
    if in_use:
        item.is_active = False
        db.commit()
        return {
            "deleted": False,
            "deactivated": True,
            "message": f"{item.name} is used in packages or bookings, so it was deactivated instead of deleted.",
        }
    db.delete(item)
    db.commit()
    return {"deleted": True, "deactivated": False, "message": f"{item.name} was deleted."}
