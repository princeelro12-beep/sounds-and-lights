"""Catalog routes (public)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.models.enums import EquipmentCategory, PackageCategory
from app.schemas.catalog import (
    AvailabilityProbe,
    AvailabilityResult,
    EquipmentOut,
    PackageDetail,
    PackageOut,
)
from app.services.availability_service import check_package_availability_by_window
from app.services.catalog_service import get_package, list_packages

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


@router.get("/equipment", response_model=list[EquipmentOut])
def list_equipment_route(
    db: SessionDep,
    category: EquipmentCategory | None = Query(None),
    addons_only: bool | None = Query(None),
):
    from app.services.catalog_service import list_equipment as _le

    return _le(db, category=category, addons_only=addons_only)


@router.get("/addons", response_model=list[EquipmentOut])
def list_addons_route(db: SessionDep):
    from app.services.catalog_service import list_equipment as _le

    return _le(db, addons_only=True)


@router.get("/packages", response_model=list[PackageOut])
def list_packages_route(
    db: SessionDep,
    category: PackageCategory | None = Query(None),
    featured: bool | None = Query(None),
    active_only: bool = Query(True),
):
    return list_packages(db, category=category, featured=featured, active_only=active_only)


@router.get("/packages/{slug}", response_model=PackageDetail)
def get_package_route(slug: str, db: SessionDep):
    package = get_package(db, slug)
    if package is None:
        from app.core.errors import NotFoundError

        raise NotFoundError(f"Package not found: {slug}")
    return package


@router.post("/availability", response_model=AvailabilityResult)
def check_availability_route(probe: AvailabilityProbe, db: SessionDep):
    from app.core.errors import NotFoundError

    package = get_package(db, probe.package_slug)
    if package is None:
        raise NotFoundError(f"Package not found: {probe.package_slug}")
    return check_package_availability_by_window(
        db,
        package_slug=probe.package_slug,
        event_date=probe.event_date,
        start_time=probe.start_time,
        end_time=probe.end_time,
        timezone=probe.timezone,
    )
