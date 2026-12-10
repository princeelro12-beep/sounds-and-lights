"""Admin promo-code CRUD."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import or_, select

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.models.admin import AdminUser
from app.models.enums import DiscountType
from app.models.promo import PromoCode
from app.schemas.admin import PromoCodeCreate, PromoCodeOut, PromoCodeUpdate
from app.services.promo_service import normalize_code

router = APIRouter(prefix="/promos", tags=["admin-promos"])


def _ensure_unique(db, code: str, exclude_id: int | None = None) -> None:
    stmt = select(PromoCode.id).where(PromoCode.code == code)
    if exclude_id is not None:
        stmt = stmt.where(PromoCode.id != exclude_id)
    if db.execute(stmt).first():
        raise ConflictError(f"Promo code {code} already exists", details={"field": "code"})


@router.get("", response_model=list[PromoCodeOut])
def list_promos(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    active_only: bool = Query(True),
    q: str | None = Query(None, max_length=100),
):
    statement = select(PromoCode)
    if active_only:
        statement = statement.where(PromoCode.is_active == True)  # noqa: E712
    if q:
        like = f"%{q.strip()}%"
        statement = statement.where(or_(PromoCode.code.ilike(like), PromoCode.description.ilike(like)))
    return db.execute(statement.order_by(PromoCode.code)).scalars().all()


@router.post("", status_code=201, response_model=PromoCodeOut)
def create_promo(
    payload: PromoCodeCreate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    code = normalize_code(payload.code)
    _ensure_unique(db, code)
    promo = PromoCode(**payload.model_dump(exclude={"code"}), code=code, uses_count=0)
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
    if data.get("code"):
        data["code"] = normalize_code(data["code"])
        _ensure_unique(db, data["code"], exclude_id=promo_id)
    elif "code" in data:
        data.pop("code")
    for field, value in data.items():
        setattr(promo, field, value)
    if promo.discount_type == DiscountType.PERCENT and promo.value > 100:
        raise ValidationError("A percentage discount can't be more than 100%")
    if promo.valid_from and promo.valid_to and promo.valid_to < promo.valid_from:
        raise ValidationError("'Valid to' must be on or after 'valid from'")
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
    db.delete(promo)  # bookings keep their promo_code text; promo_id is set to NULL
    db.commit()
    return Response(status_code=204)
