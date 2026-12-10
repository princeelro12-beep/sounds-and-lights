"""Admin promo-code CRUD."""

from __future__ import annotations

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import ConflictError, NotFoundError
from app.models.admin import AdminUser
from app.models.promo import PromoCode
from app.schemas.admin import PromoCodeCreate, PromoCodeOut, PromoCodeUpdate
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

router = APIRouter(prefix="/promos", tags=["admin-promos"])


@router.get("", response_model=list[PromoCodeOut])
def list_promos(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    active_only: bool = Query(True),
    q: str | None = Query(None),
):
    statement = select(PromoCode)
    if active_only:
        statement = statement.where(PromoCode.is_active == True)  # noqa: E712
    if q:
        like = f"%{q}%"
        statement = statement.where(PromoCode.code.ilike(like) | PromoCode.description.ilike(like))
    statement = statement.order_by(PromoCode.code)
    return db.execute(statement).scalars().all()


@router.post("", status_code=201, response_model=PromoCodeOut)
def create_promo(
    payload: PromoCodeCreate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    existing = db.execute(select(PromoCode).where(PromoCode.code == payload.code.upper().strip())).scalars().first()
    if existing:
        raise ConflictError(f"Promo code already exists: {payload.code}")
    from app.models.enums import DiscountType

    try:
        discount_type = DiscountType(payload.discount_type)
    except ValueError:
        from app.core.errors import ValidationError

        raise ValidationError("discount_type must be 'percent' or 'fixed'")
    promo = PromoCode(
        code=payload.code.upper().strip(),
        description=payload.description,
        discount_type=discount_type,
        value=payload.value,
        min_subtotal=payload.min_subtotal,
        valid_from=payload.valid_from,
        valid_to=payload.valid_to,
        max_uses=payload.max_uses,
        uses_count=0,
        is_active=payload.is_active,
    )
    db.add(promo)
    db.commit()
    db.refresh(promo)
    return promo


@router.patch("/{promo_id}", response_model=PromoCodeOut)
def update_promo(
    promo_id: int,
    payload: PromoCodeUpdate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    promo = db.get(PromoCode, promo_id)
    if promo is None:
        raise NotFoundError("Promo code not found")
    data = payload.model_dump(exclude_unset=True)
    if "code" in data and data["code"]:
        data["code"] = data["code"].upper().strip()
        existing = db.execute(
            select(PromoCode).where(PromoCode.code == data["code"], PromoCode.id != promo_id)
        ).scalars().first()
        if existing:
            raise ConflictError(f"Promo code already exists: {data['code']}")
    for field, value in data.items():
        setattr(promo, field, value)
    db.commit()
    db.refresh(promo)
    return promo


@router.delete("/{promo_id}", status_code=204)
def delete_promo(
    promo_id: int,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    promo = db.get(PromoCode, promo_id)
    if promo is None:
        raise NotFoundError("Promo code not found")
    db.delete(promo)
    db.commit()
    return None
