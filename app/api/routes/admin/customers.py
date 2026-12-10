"""Admin customer management: list, detail, activate/deactivate, verify."""

from __future__ import annotations

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import ConflictError, NotFoundError
from app.models.admin import AdminUser
from app.models.booking import Booking
from app.models.customer import CustomerUser
from app.schemas.admin import CustomerOut, CustomerUpdate
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

router = APIRouter(prefix="/customers", tags=["admin-customers"])


@router.get("", response_model=list[CustomerOut])
def list_customers(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    q: str | None = Query(None),
    active: bool | None = Query(None),
    verified: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    statement = select(CustomerUser)
    if q:
        like = f"%{q}%"
        statement = statement.where(
            or_(
                CustomerUser.username.ilike(like),
                CustomerUser.email.ilike(like),
                CustomerUser.full_name.ilike(like),
            )
        )
    if active is not None:
        statement = statement.where(CustomerUser.is_active == active)
    if verified is not None:
        statement = statement.where(CustomerUser.is_verified == verified)
    statement = statement.order_by(CustomerUser.created_at.desc()).limit(limit).offset(offset)
    customers = db.execute(statement).scalars().all()

    # attach booking counts
    ids = [c.id for c in customers]
    counts: dict[int, int] = {}
    if ids:
        rows = db.execute(
            select(Booking.customer_user_id, func.count(Booking.id))
            .where(Booking.customer_user_id.in_(ids))
            .group_by(Booking.customer_user_id)
        ).all()
        counts = {int(cid): int(n) for cid, n in rows if cid is not None}
    result = []
    for c in customers:
        result.append(
            CustomerOut(
                id=c.id,
                username=c.username,
                email=c.email,
                full_name=c.full_name,
                is_active=c.is_active,
                is_verified=c.is_verified,
                booking_count=counts.get(c.id, 0),
                created_at=c.created_at,
            )
        )
    return result


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(
    customer_id: int,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
):
    customer = db.get(CustomerUser, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")
    booking_count = db.scalar(select(func.count(Booking.id)).where(Booking.customer_user_id == customer_id)) or 0
    return CustomerOut(
        id=customer.id,
        username=customer.username,
        email=customer.email,
        full_name=customer.full_name,
        is_active=customer.is_active,
        is_verified=customer.is_verified,
        booking_count=int(booking_count),
        created_at=customer.created_at,
    )


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    customer = db.get(CustomerUser, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")
    if payload.email is not None:
        existing = (
            db.execute(select(CustomerUser).where(CustomerUser.email == payload.email, CustomerUser.id != customer.id))
            .scalars()
            .first()
        )
        if existing is not None:
            raise ConflictError("Email already in use")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    db.commit()
    db.refresh(customer)
    booking_count = db.scalar(select(func.count(Booking.id)).where(Booking.customer_user_id == customer_id)) or 0
    return CustomerOut(
        id=customer.id,
        username=customer.username,
        email=customer.email,
        full_name=customer.full_name,
        is_active=customer.is_active,
        is_verified=customer.is_verified,
        booking_count=int(booking_count),
        created_at=customer.created_at,
    )
