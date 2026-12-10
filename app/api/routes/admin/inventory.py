"""Admin equipment inventory CRUD."""

from __future__ import annotations

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import NotFoundError
from app.models.admin import AdminUser
from app.models.enums import EquipmentCategory
from app.models.equipment import Equipment
from app.schemas.admin import EquipmentCreate, EquipmentUpdate
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

router = APIRouter(prefix="/inventory", tags=["admin-inventory"])


@router.get("")
def list_inventory(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    category: EquipmentCategory | None = Query(None),
    addons_only: bool | None = Query(None),
    active_only: bool = Query(True),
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


@router.post("", status_code=201)
def create_equipment(
    payload: EquipmentCreate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    existing = db.execute(select(Equipment).where(Equipment.slug == payload.slug)).scalars().first()
    if existing:
        from app.core.errors import ConflictError

        raise ConflictError(f"Slug already exists: {payload.slug}")
    item = Equipment(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{equipment_id}")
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
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{equipment_id}", status_code=204)
def delete_equipment(
    equipment_id: int,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    item = db.get(Equipment, equipment_id)
    if item is None:
        raise NotFoundError("Equipment not found")
    db.delete(item)
    db.commit()
    return None
