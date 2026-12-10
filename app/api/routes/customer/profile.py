"""Customer profile routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.api.deps import SessionDep, require_customer
from app.core.errors import ConflictError, UnauthorizedError, ValidationError
from app.core.security import hash_password, verify_password
from app.models.customer import CustomerUser
from app.schemas.customer import CustomerChangePassword, CustomerOut, CustomerUpdate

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
        email = str(payload.email).strip().lower()
        taken = db.execute(
            select(CustomerUser.id).where(func.lower(CustomerUser.email) == email, CustomerUser.id != customer.id)
        ).first()
        if taken:
            raise ConflictError("That email is already used by another account", details={"field": "email"})
        customer.email = email
    if payload.full_name is not None:
        customer.full_name = payload.full_name.strip() or None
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
        raise UnauthorizedError("Your current password is incorrect", details={"field": "current_password"})
    if payload.current_password == payload.new_password:
        raise ValidationError("Choose a new password that's different from your current one")
    customer.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"ok": True}
