"""Standalone availability endpoint."""

from __future__ import annotations

from datetime import date, time

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.core.errors import NotFoundError, ValidationError
from app.schemas.catalog import AvailabilityProbe, AvailabilityResult
from app.services.availability_service import check_package_availability_by_window
from app.services.catalog_service import get_package_by_id

router = APIRouter(prefix="/api/availability", tags=["availability"])


@router.post("", response_model=AvailabilityResult)
def check_availability_body(probe: AvailabilityProbe, db: SessionDep):
    return check_package_availability_by_window(
        db,
        package_slug=probe.package_slug,
        event_date=probe.event_date,
        start_time=probe.start_time,
        end_time=probe.end_time,
        timezone=probe.timezone,
    )


@router.get("", response_model=AvailabilityResult)
def check_availability_query(
    db: SessionDep,
    event_date: date = Query(...),
    start_time: time = Query(...),
    end_time: time = Query(...),
    package_slug: str | None = Query(None, max_length=160),
    package_id: int | None = Query(None),
    timezone: str | None = Query(None, max_length=64),
):
    slug = package_slug
    if slug is None and package_id is not None:
        package = get_package_by_id(db, package_id)
        if package is None:
            raise NotFoundError(f"Package not found: {package_id}")
        slug = package.slug
    if slug is None:
        raise ValidationError("package_slug or package_id is required")
    return check_package_availability_by_window(
        db,
        package_slug=slug,
        event_date=event_date,
        start_time=start_time,
        end_time=end_time,
        timezone=timezone,
    )
