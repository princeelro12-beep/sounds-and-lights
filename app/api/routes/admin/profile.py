"""Admin profile routes."""

from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import func, select

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.config import BASE_DIR
from app.core.errors import ConflictError, UnauthorizedError, ValidationError
from app.core.security import hash_password, verify_password
from app.models.admin import AdminUser
from app.schemas.admin import AdminChangePassword, AdminProfileOut, AdminUpdate

router = APIRouter(prefix="/profile", tags=["admin-profile"])

MAX_IMAGE_SIZE = 2 * 1024 * 1024
UPLOAD_ROOT = BASE_DIR / "static" / "uploads" / "admin"
UPLOAD_URL_PREFIX = "/static/uploads/admin"


def _sniff_image(data: bytes) -> str | None:
    """Identify the image type from its magic bytes (never trust the client's content type)."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) > 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _remove_uploaded(url: str | None) -> None:
    if not url or not url.startswith(UPLOAD_URL_PREFIX + "/"):
        return
    path = (UPLOAD_ROOT / url[len(UPLOAD_URL_PREFIX) + 1 :]).resolve()
    if UPLOAD_ROOT.resolve() in path.parents and path.is_file():
        path.unlink(missing_ok=True)


@router.get("", response_model=AdminProfileOut)
def get_profile(admin: AdminUser = Depends(require_admin)):
    return admin


@router.patch("", response_model=AdminProfileOut)
def update_profile(
    payload: AdminUpdate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    data = payload.model_dump(exclude_unset=True)
    if data.get("email"):
        email = str(data["email"]).strip().lower()
        taken = db.execute(
            select(AdminUser.id).where(func.lower(AdminUser.email) == email, AdminUser.id != admin.id)
        ).first()
        if taken:
            raise ConflictError("That email is already used by another admin", details={"field": "email"})
        admin.email = email
    if "full_name" in data:
        admin.full_name = (data["full_name"] or "").strip() or None
    if "profile_image_url" in data and not data["profile_image_url"]:
        _remove_uploaded(admin.profile_image_url)
        admin.profile_image_url = None
    db.commit()
    db.refresh(admin)
    return admin


@router.post("/change-password")
def change_password(
    payload: AdminChangePassword,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    if not verify_password(payload.current_password, admin.password_hash):
        raise UnauthorizedError("Your current password is incorrect", details={"field": "current_password"})
    if payload.current_password == payload.new_password:
        raise ValidationError("Choose a new password that's different from your current one")
    admin.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"ok": True}


@router.post("/upload-image")
def upload_image(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
    file: UploadFile = File(...),
):
    contents = file.file.read(MAX_IMAGE_SIZE + 1)
    if len(contents) > MAX_IMAGE_SIZE:
        raise ValidationError("That image is too large — the maximum size is 2 MB")
    ext = _sniff_image(contents)
    if ext is None:
        raise ValidationError("Please upload a JPEG, PNG or WebP image")

    folder: Path = UPLOAD_ROOT / str(admin.id)
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{secrets.token_urlsafe(16)}.{ext}"
    (folder / filename).write_bytes(contents)

    _remove_uploaded(admin.profile_image_url)
    admin.profile_image_url = f"{UPLOAD_URL_PREFIX}/{admin.id}/{filename}"
    db.commit()
    return {"url": admin.profile_image_url}
