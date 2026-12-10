"""Standalone availability endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.core.errors import NotFoundError
from app.schemas.catalog import AvailabilityProbe, AvailabilityResult
from app.services.availability_service import check_package_availability_by_window

router = APIRouter(prefix="/api/availability", tags=["availability"])


@router.api_route("", methods=["GET", "POST"], response_model=AvailabilityResult)
def check_availability_query(
    db: SessionDep,
    package_id: int | None = Query(None),
    package_slug: str | None = Query(None),
    event_date: str | None = Query(None),
    start_time: str | None = Query(None),
    end_time: str | None = Query(None),
    timezone: str | None = Query(None),
    body: AvailabilityProbe | None = None,
):
    if body is not None:
        package_slug = body.package_slug
        event_date = body.event_date
        start_time = body.start_time
        end_time = body.end_time
        timezone = body.timezone
    slug = package_slug
    if slug is None and package_id is not None:
        from app.services.catalog_service import get_package_by_id

        package = get_package_by_id(db, package_id)
        if package is None:
            raise NotFoundError(f"Package not found: {package_id}")
        slug = package.slug
    if slug is None:
        raise NotFoundError("package_slug or package_id is required")
    return check_package_availability_by_window(
        db,
        package_slug=slug,
        event_date=event_date,
        start_time=start_time,
        end_time=end_time,
        timezone=timezone,
    )
