"""FastAPI dependencies: DB session, admin auth, CSRF guard."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import constant_time_equals, verify_csrf_token, verify_payload
from app.models.admin import AdminUser
from app.models.customer import CustomerUser

SessionDep = Annotated[Session, Depends(get_db)]


async def get_current_admin(request: Request, db: SessionDep) -> AdminUser | None:
    """Resolve the logged-in admin from the signed session cookie."""
    token = request.cookies.get(settings.cookie_name)
    if not token:
        return None
    payload = verify_payload(token, secret=settings.secret_key)
    if not payload:
        return None
    admin = db.get(AdminUser, int(payload["user_id"]))
    if admin is None or not admin.is_active:
        return None
    return admin


async def require_admin(
    admin: Annotated[AdminUser | None, Depends(get_current_admin)],
) -> AdminUser:
    if admin is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return admin


def require_csrf(request: Request) -> None:
    """Double-submit CSRF guard for state-changing admin endpoints."""
    if request.method in {"GET", "HEAD", "OPTIONS", "TRACE"}:
        return
    cookie_token = request.cookies.get("fd_csrf")
    header_token = request.headers.get("x-csrf-token")
    if not cookie_token or not header_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing")
    if not constant_time_equals(cookie_token, header_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token mismatch")
    if not verify_csrf_token(header_token, secret=settings.secret_key):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token")


async def get_current_customer(request: Request, db: SessionDep) -> CustomerUser | None:
    """Resolve the logged-in customer from the signed session cookie."""
    token = request.cookies.get(settings.customer_cookie_name)
    if not token:
        return None
    payload = verify_payload(token, secret=settings.secret_key)
    if not payload:
        return None
    customer = db.get(CustomerUser, int(payload["user_id"]))
    if customer is None or not customer.is_active:
        return None
    return customer


async def require_customer(
    customer: Annotated[CustomerUser | None, Depends(get_current_customer)],
) -> CustomerUser:
    if customer is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return customer
