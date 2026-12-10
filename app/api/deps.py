"""FastAPI dependencies: DB session, admin/customer auth, CSRF guard."""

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

ADMIN_CSRF_COOKIE = "fd_csrf"


def _user_id_from_cookie(request: Request, cookie_name: str) -> int | None:
    token = request.cookies.get(cookie_name)
    if not token:
        return None
    payload = verify_payload(token, secret=settings.secret_key)
    if not payload:
        return None
    try:
        return int(payload["user_id"])
    except (KeyError, TypeError, ValueError):
        return None


def get_current_admin(request: Request, db: SessionDep) -> AdminUser | None:
    """Resolve the logged-in admin from the signed session cookie."""
    user_id = _user_id_from_cookie(request, settings.cookie_name)
    if user_id is None:
        return None
    admin = db.get(AdminUser, user_id)
    if admin is None or not admin.is_active:
        return None
    return admin


def require_admin(
    admin: Annotated[AdminUser | None, Depends(get_current_admin)],
) -> AdminUser:
    if admin is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Please sign in to continue")
    return admin


def _check_double_submit(request: Request, cookie_name: str) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS", "TRACE"}:
        return
    cookie_token = request.cookies.get(cookie_name)
    header_token = request.headers.get("x-csrf-token")
    if not cookie_token or not header_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your session has expired. Please refresh the page and try again.",
        )
    if not constant_time_equals(cookie_token, header_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token mismatch")
    if not verify_csrf_token(header_token, secret=settings.secret_key):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token")


def require_csrf(request: Request) -> None:
    """Double-submit CSRF guard for state-changing admin endpoints.

    Customer endpoints rely on the ``SameSite=Lax`` session cookie, which
    browsers do not send on cross-site POST/PATCH requests.
    """
    _check_double_submit(request, ADMIN_CSRF_COOKIE)


def get_current_customer(request: Request, db: SessionDep) -> CustomerUser | None:
    """Resolve the logged-in customer from the signed session cookie.

    The result is cached on ``request.state`` so templates (navbar) can show the
    signed-in user without opening a second DB session — on SQLite a second
    session would block on the request's ``BEGIN IMMEDIATE`` lock.
    """
    if getattr(request.state, "customer_resolved", False):
        return request.state.current_customer
    customer = None
    user_id = _user_id_from_cookie(request, settings.customer_cookie_name)
    if user_id is not None:
        customer = db.get(CustomerUser, user_id)
        if customer is not None and not customer.is_active:
            customer = None
    request.state.current_customer = customer
    request.state.customer_resolved = True
    return customer


def require_customer(
    customer: Annotated[CustomerUser | None, Depends(get_current_customer)],
) -> CustomerUser:
    if customer is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Please sign in to continue")
    return customer
