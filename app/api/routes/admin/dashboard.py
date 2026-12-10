"""Admin dashboard & stats."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import SessionDep, require_admin
from app.models.admin import AdminUser
from app.schemas.admin import AdminStats
from app.services.dashboard_service import admin_stats

router = APIRouter(prefix="/dashboard", tags=["admin-dashboard"])


@router.get("/stats", response_model=AdminStats)
def dashboard_stats(db: SessionDep, admin: AdminUser = Depends(require_admin)):
    return admin_stats(db)
