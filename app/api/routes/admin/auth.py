"""Admin authentication routes."""

from __future__ import annotations

from app.api.deps import SessionDep, require_admin
from app.core.config import settings
from app.core.errors import UnauthorizedError
from app.core.security import sign_payload, verify_password
from app.models.admin import AdminUser
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import select

router = APIRouter(prefix="/auth", tags=["admin-auth"])


class AdminLoginIn(BaseModel):
    username: str
    password: str


def _set_session_cookies(response: Response, admin_id: int) -> str:
    session_token = sign_payload(
        {"user_id": admin_id},
        secret=settings.secret_key,
        expires_in_seconds=settings.session_ttl_hours * 3600,
    )
    import secrets

    csrf_token = sign_payload(
        {"nonce": secrets.token_urlsafe(16)},
        secret=settings.secret_key,
        expires_in_seconds=settings.session_ttl_hours * 3600,
    )
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        settings.cookie_name,
        session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        "fd_csrf",
        csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    return csrf_token


@router.post("/login")
def admin_login(credentials: AdminLoginIn, response: Response, db: SessionDep):
    admin = db.execute(select(AdminUser).where(AdminUser.username == credentials.username)).scalars().first()
    if admin is None or not verify_password(credentials.password, admin.password_hash):
        raise UnauthorizedError("Invalid username or password")
    _set_session_cookies(response, admin.id)
    return {
        "ok": True,
        "admin": {"id": admin.id, "username": admin.username, "role": admin.role.value},
    }


@router.post("/logout")
def admin_logout(response: Response, _admin: AdminUser = Depends(require_admin)):
    response.delete_cookie(settings.cookie_name, path="/")
    response.delete_cookie("fd_csrf", path="/")
    return {"ok": True}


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
