"""Customer authentication routes."""

from __future__ import annotations

from app.api.deps import SessionDep, require_customer
from app.core.config import settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import hash_password, sign_payload, verify_password
from app.models.customer import CustomerUser
from app.schemas.customer import (
    CustomerLoginIn,
    CustomerOut,
    CustomerRegisterIn,
)
from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

router = APIRouter(prefix="/api/customer/auth", tags=["customer-auth"])


def _set_session_cookies(response: Response, customer_id: int) -> None:
    import secrets

    session_token = sign_payload(
        {"user_id": customer_id},
        secret=settings.secret_key,
        expires_in_seconds=settings.session_ttl_hours * 3600,
    )
    csrf_token = sign_payload(
        {"nonce": secrets.token_urlsafe(16)},
        secret=settings.secret_key,
        expires_in_seconds=settings.session_ttl_hours * 3600,
    )
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        settings.customer_cookie_name,
        session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        "fd_customer_csrf",
        csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


@router.post("/register", response_model=CustomerOut, status_code=201)
def customer_register(data: CustomerRegisterIn, response: Response, db: SessionDep):
    existing = (
        db.execute(
            select(CustomerUser).where((CustomerUser.username == data.username) | (CustomerUser.email == data.email))
        )
        .scalars()
        .first()
    )
    if existing is not None:
        raise ConflictError("Username or email already registered")

    customer = CustomerUser(
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        is_active=True,
        is_verified=False,
    )
    db.add(customer)
    db.flush()
    db.commit()
    db.refresh(customer)
    _set_session_cookies(response, customer.id)
    return customer


@router.post("/login")
def customer_login(credentials: CustomerLoginIn, response: Response, db: SessionDep):
    customer = db.execute(select(CustomerUser).where(CustomerUser.username == credentials.username)).scalars().first()
    if customer is None or not verify_password(credentials.password, customer.password_hash):
        raise UnauthorizedError("Invalid username or password")
    if not customer.is_active:
        raise UnauthorizedError("Account is inactive")
    _set_session_cookies(response, customer.id)
    return {
        "ok": True,
        "customer": {
            "id": customer.id,
            "username": customer.username,
            "email": customer.email,
            "role": "customer",
        },
    }


@router.post("/logout")
def customer_logout(response: Response, _customer: CustomerUser = Depends(require_customer)):
    response.delete_cookie(settings.customer_cookie_name, path="/")
    response.delete_cookie("fd_customer_csrf", path="/")
    return {"ok": True}


@router.get("/me", response_model=CustomerOut)
def customer_me(customer: CustomerUser = Depends(require_customer)):
    return customer
