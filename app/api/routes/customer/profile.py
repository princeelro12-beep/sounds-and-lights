"""Customer profile routes."""

from __future__ import annotations

from app.api.deps import SessionDep, require_customer
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import hash_password, verify_password
from app.models.customer import CustomerUser
from app.schemas.customer import CustomerChangePassword, CustomerOut, CustomerUpdate
from fastapi import APIRouter, Depends
from sqlalchemy import select

router = APIRouter(prefix="/api/customer/profile", tags=["customer-profile"])


@router.get("", response_model=CustomerOut)
def get_profile(customer: CustomerUser = Depends(require_customer)):
    return customer


@router.patch("", response_model=CustomerOut)
def update_profile(
    payload: CustomerUpdate,
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
):
    if payload.email is not None:
        existing = db.execute(
            select(CustomerUser).where(
                CustomerUser.email == payload.email, CustomerUser.id != customer.id
            )
        ).scalars().first()
        if existing is not None:
            raise ConflictError("Email already in use")
        customer.email = payload.email
    if payload.full_name is not None:
        customer.full_name = payload.full_name
    db.commit()
    db.refresh(customer)
    return customer


@router.post("/change-password")
def change_password(
    payload: CustomerChangePassword,
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
):
    if not verify_password(payload.current_password, customer.password_hash):
        raise UnauthorizedError("Current password is incorrect")
    customer.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"ok": True}
