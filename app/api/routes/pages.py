"""HTML page routes (server-rendered with Jinja2 + Tailwind)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.responses import RedirectResponse

from app.api.deps import SessionDep, get_current_admin
from app.services.catalog_service import list_packages

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")


async def require_admin_page(request: Request, db: SessionDep):
    admin = await get_current_admin(request, db)
    if admin is None:
        return RedirectResponse(url="/admin/login?next=" + request.url.path, status_code=302)
    return admin


@router.get("/", response_class=HTMLResponse)
def index(request: Request, db: SessionDep):
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "request": request,
            "packages": list_packages(db, featured=True, active_only=True),
        },
    )


@router.get("/packages", response_class=HTMLResponse)
def packages_page(request: Request, db: SessionDep):
    return templates.TemplateResponse(
        request,
        "packages.html",
        {"request": request, "packages": list_packages(db, active_only=True)},
    )


@router.get("/packages/{slug}", response_class=HTMLResponse)
def package_detail_page(request: Request, slug: str, db: SessionDep):
    from app.core.errors import NotFoundError
    from app.services.catalog_service import get_package

    package = get_package(db, slug)
    if package is None:
        raise NotFoundError(f"Package not found: {slug}")
    return templates.TemplateResponse(request, "package_detail.html", {"request": request, "package": package})


@router.get("/book", response_class=HTMLResponse)
def book_page(request: Request, db: SessionDep):
    package_slug = request.query_params.get("package")
    return templates.TemplateResponse(
        request,
        "book.html",
        {
            "request": request,
            "packages": list_packages(db, active_only=True),
            "package_slug": package_slug,
        },
    )


@router.get("/chat", response_class=HTMLResponse)
def chat_page(request: Request):
    return templates.TemplateResponse(request, "chat.html", {"request": request})


@router.get("/booking/lookup", response_class=HTMLResponse)
def booking_lookup_page(request: Request):
    return templates.TemplateResponse(request, "booking_lookup.html", {"request": request})


@router.get("/booking/{reference}", response_class=HTMLResponse)
def booking_status_page(request: Request, reference: str):
    return templates.TemplateResponse(request, "booking_status.html", {"request": request, "reference": reference})


@router.get("/customer/login", response_class=HTMLResponse)
def customer_login_page(request: Request):
    return templates.TemplateResponse(request, "customer/login.html", {"request": request})


@router.get("/customer/register", response_class=HTMLResponse)
def customer_register_page(request: Request):
    return templates.TemplateResponse(request, "customer/register.html", {"request": request})


# ------------------------------------------------------------------ admin pages
@router.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request):
    return templates.TemplateResponse(request, "admin/login.html", {"request": request})


@router.get("/admin/dashboard", response_class=HTMLResponse)
def admin_dashboard_page(request: Request, db: SessionDep, admin=Depends(require_admin_page)):
    if isinstance(admin, RedirectResponse):
        return admin
    return templates.TemplateResponse(request, "admin/dashboard.html", {"request": request, "admin": admin})


@router.get("/admin/inventory", response_class=HTMLResponse)
def admin_inventory_page(request: Request, db: SessionDep, admin=Depends(require_admin_page)):
    if isinstance(admin, RedirectResponse):
        return admin
    return templates.TemplateResponse(request, "admin/inventory.html", {"request": request, "admin": admin})


@router.get("/admin/packages", response_class=HTMLResponse)
def admin_packages_page(request: Request, db: SessionDep, admin=Depends(require_admin_page)):
    if isinstance(admin, RedirectResponse):
        return admin
    return templates.TemplateResponse(request, "admin/packages.html", {"request": request, "admin": admin})


@router.get("/admin/bookings", response_class=HTMLResponse)
def admin_bookings_page(request: Request, db: SessionDep, admin=Depends(require_admin_page)):
    if isinstance(admin, RedirectResponse):
        return admin
    return templates.TemplateResponse(request, "admin/bookings.html", {"request": request, "admin": admin})


@router.get("/admin/schedule", response_class=HTMLResponse)
def admin_schedule_page(request: Request, db: SessionDep, admin=Depends(require_admin_page)):
    if isinstance(admin, RedirectResponse):
        return admin
    return templates.TemplateResponse(request, "admin/schedule.html", {"request": request, "admin": admin})


@router.get("/admin/customers", response_class=HTMLResponse)
def admin_customers_page(request: Request, db: SessionDep, admin=Depends(require_admin_page)):
    if isinstance(admin, RedirectResponse):
        return admin
    return templates.TemplateResponse(request, "admin/customers.html", {"request": request, "admin": admin})


@router.get("/admin", response_class=HTMLResponse)
@router.get("/admin/", response_class=HTMLResponse)
def admin_root_page(request: Request, db: SessionDep, admin=Depends(require_admin_page)):
    if isinstance(admin, RedirectResponse):
        return admin
    return templates.TemplateResponse(request, "admin/dashboard.html", {"request": request, "admin": admin})
