"""Admin API index: single mount point for every admin sub-router."""

from __future__ import annotations

from app.api.deps import SessionDep, require_admin
from app.api.routes.admin.auth import router as auth_router
from app.api.routes.admin.bookings import router as bookings_router
from app.api.routes.admin.customers import router as customers_router
from app.api.routes.admin.dashboard import router as dashboard_router
from app.api.routes.admin.earnings import router as earnings_router
from app.api.routes.admin.inventory import router as inventory_router
from app.api.routes.admin.packages import router as packages_router
from app.api.routes.admin.promos import router as promos_router
from app.api.routes.admin.profile import router as profile_router
from app.models.admin import AdminUser
from app.models.booking import Booking
from app.models.booking import BookingStatus
from app.models.customer import CustomerUser
from app.models.equipment import Equipment
from app.models.package import Package
from app.schemas.admin import AdminIndexOut
from fastapi import APIRouter, Depends
from sqlalchemy import func, select

router = APIRouter(prefix="/api/admin", tags=["admin"])


router.include_router(auth_router)
router.include_router(dashboard_router)
router.include_router(packages_router)
router.include_router(promos_router)
router.include_router(inventory_router)
router.include_router(bookings_router)
router.include_router(customers_router)
router.include_router(profile_router)
router.include_router(earnings_router)


@router.get("", response_model=AdminIndexOut)
def admin_index(db: SessionDep, admin: AdminUser = Depends(require_admin)):
    total_bookings = db.scalar(select(func.count(Booking.id))) or 0
    pending_bookings = db.scalar(select(func.count(Booking.id)).where(Booking.status == BookingStatus.PENDING)) or 0
    total_customers = db.scalar(select(func.count(CustomerUser.id))) or 0
    total_packages = db.scalar(select(func.count(Package.id))) or 0
    total_inventory_items = db.scalar(select(func.count(Equipment.id))) or 0
    return AdminIndexOut(
        total_bookings=int(total_bookings),
        pending_bookings=int(pending_bookings),
        total_customers=int(total_customers),
        total_packages=int(total_packages),
        total_inventory_items=int(total_inventory_items),
    )
