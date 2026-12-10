"""Admin authentication routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import ADMIN_CSRF_COOKIE, SessionDep, require_admin
from app.core.config import settings
from app.core.errors import UnauthorizedError
from app.core.security import random_token, sign_payload, verify_password
from app.models.admin import AdminUser

router = APIRouter(prefix="/auth", tags=["admin-auth"])


class AdminLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


def _set_session_cookies(response: Response, admin_id: int) -> str:
    max_age = settings.session_ttl_hours * 3600
    session_token = sign_payload({"user_id": admin_id}, secret=settings.secret_key, expires_in_seconds=max_age)
    csrf_token = sign_payload({"nonce": random_token(16)}, secret=settings.secret_key, expires_in_seconds=max_age)
    common = {"secure": settings.cookie_secure, "samesite": "lax", "max_age": max_age, "path": "/"}
    response.set_cookie(settings.cookie_name, session_token, httponly=True, **common)
    response.set_cookie(ADMIN_CSRF_COOKIE, csrf_token, httponly=False, **common)
    return csrf_token


@router.post("/login")
def admin_login(credentials: AdminLoginIn, response: Response, db: SessionDep):
    identifier = credentials.username.strip().lower()
    admin = (
        db.execute(
            select(AdminUser).where(
                (func.lower(AdminUser.username) == identifier) | (func.lower(AdminUser.email) == identifier)
            )
        )
        .scalars()
        .first()
    )
    if admin is None or not verify_password(credentials.password, admin.password_hash):
        raise UnauthorizedError("Incorrect username or password")
    if not admin.is_active:
        raise UnauthorizedError("This admin account is disabled")
    _set_session_cookies(response, admin.id)
    return {
        "ok": True,
        "admin": {"id": admin.id, "username": admin.username, "role": admin.role.value},
    }


@router.post("/logout")
def admin_logout(request: Request):
    """Sign out. Works even if the session already expired."""
    wants_json = "application/json" in (request.headers.get("accept") or "")
    response: Response = (
        JSONResponse({"ok": True}) if wants_json else RedirectResponse(url="/admin/login", status_code=303)
    )
    for name in (settings.cookie_name, ADMIN_CSRF_COOKIE):
        response.delete_cookie(name, path="/", secure=settings.cookie_secure, samesite="lax")
    return response


@router.get("/me")
def admin_me(admin: AdminUser = Depends(require_admin)):
    return {
        "id": admin.id,
        "username": admin.username,
        "email": admin.email,
        "full_name": admin.full_name,
        "role": admin.role.value,
        "is_active": admin.is_active,
    }
