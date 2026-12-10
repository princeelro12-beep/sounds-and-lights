"""Customer authentication routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import func, or_, select

from app.api.deps import SessionDep, require_customer
from app.core.config import settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import hash_password, random_token, sign_payload, verify_password
from app.models.customer import CustomerUser
from app.schemas.customer import CustomerLoginIn, CustomerOut, CustomerRegisterIn

router = APIRouter(prefix="/api/customer/auth", tags=["customer-auth"])

CUSTOMER_CSRF_COOKIE = "fd_customer_csrf"


def _set_session_cookies(response: Response, customer_id: int) -> None:
    max_age = settings.session_ttl_hours * 3600
    session_token = sign_payload({"user_id": customer_id}, secret=settings.secret_key, expires_in_seconds=max_age)
    csrf_token = sign_payload({"nonce": random_token(16)}, secret=settings.secret_key, expires_in_seconds=max_age)
    common = {"secure": settings.cookie_secure, "samesite": "lax", "max_age": max_age, "path": "/"}
    response.set_cookie(settings.customer_cookie_name, session_token, httponly=True, **common)
    response.set_cookie(CUSTOMER_CSRF_COOKIE, csrf_token, httponly=False, **common)


def _clear_session_cookies(response: Response) -> None:
    for name in (settings.customer_cookie_name, CUSTOMER_CSRF_COOKIE):
        response.delete_cookie(name, path="/", secure=settings.cookie_secure, samesite="lax")


@router.post("/register", response_model=CustomerOut, status_code=201)
def customer_register(data: CustomerRegisterIn, response: Response, db: SessionDep):
    username = data.username.strip()
    email = str(data.email).strip().lower()
    if db.execute(select(CustomerUser.id).where(func.lower(CustomerUser.username) == username.lower())).first():
        raise ConflictError("That username is taken — please choose another", details={"field": "username"})
    if db.execute(select(CustomerUser.id).where(func.lower(CustomerUser.email) == email)).first():
        raise ConflictError(
            "An account with this email already exists. Try signing in instead.", details={"field": "email"}
        )

    customer = CustomerUser(
        username=username,
        email=email,
        password_hash=hash_password(data.password),
        full_name=(data.full_name or "").strip() or None,
        is_active=True,
        is_verified=False,
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    _set_session_cookies(response, customer.id)
    return customer


@router.post("/login")
def customer_login(credentials: CustomerLoginIn, response: Response, db: SessionDep):
    """Sign in with either username or email address."""
    identifier = credentials.username.strip().lower()
    customer = (
        db.execute(
            select(CustomerUser).where(
                or_(func.lower(CustomerUser.username) == identifier, func.lower(CustomerUser.email) == identifier)
            )
        )
        .scalars()
        .first()
    )
    if customer is None or not verify_password(credentials.password, customer.password_hash):
        raise UnauthorizedError("Incorrect username/email or password")
    if not customer.is_active:
        raise UnauthorizedError("This account has been deactivated. Please contact us for help.")
    _set_session_cookies(response, customer.id)
    return {
        "ok": True,
        "customer": {
            "id": customer.id,
            "username": customer.username,
            "email": customer.email,
            "full_name": customer.full_name,
            "role": "customer",
        },
    }


@router.post("/logout")
def customer_logout(request: Request):
    """Sign out. Works even if the session already expired.

    JSON callers get ``{"ok": true}``; a plain HTML form post is redirected home.
    """
    wants_json = "application/json" in (request.headers.get("accept") or "")
    response: Response = JSONResponse({"ok": True}) if wants_json else RedirectResponse(url="/", status_code=303)
    _clear_session_cookies(response)
    return response


@router.get("/me", response_model=CustomerOut)
def customer_me(customer: CustomerUser = Depends(require_customer)):
    return customer
