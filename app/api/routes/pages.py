"""HTML page routes (server-rendered with Jinja2 + Tailwind)."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from starlette.responses import RedirectResponse

from app.api.deps import SessionDep, get_current_admin, get_current_customer
from app.core.config import settings
from app.core.errors import NotFoundError
from app.core.time_utils import to_local, utcnow
from app.models.booking import Booking, BookingEquipment
from app.models.enums import BookingStatus, PackageCategory
from app.services.booking_service import (
    allowed_transitions,
    booking_access_token,
    booking_manage_url,
    cancellation_block_reason,
    verify_booking_access,
)
from app.services.calendar_service import build_ics, google_calendar_url
from app.services.catalog_service import get_package, list_equipment, list_packages
from app.services.dashboard_service import admin_overview, customer_home, customer_summary
from app.services.message_service import get_customer_conversations, get_customer_unread_count
from app.web import render

def _attach_customer(request: Request, db: SessionDep) -> None:
    """Resolve the signed-in customer once per page (cached on request.state for the navbar)."""
    get_current_customer(request, db)


router = APIRouter(tags=["pages"], include_in_schema=False, dependencies=[Depends(_attach_customer)])


def _safe_next(value: str | None, default: str) -> str:
    """Only allow same-site relative redirects (prevents open redirects)."""
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return default


def _login_redirect(request: Request, login_path: str) -> RedirectResponse:
    target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(url=f"{login_path}?next={quote(target)}", status_code=302)


def _customer_or_redirect(request: Request, db):
    customer = get_current_customer(request, db)
    return customer if customer is not None else _login_redirect(request, "/customer/login")


def _admin_or_redirect(request: Request, db):
    admin = get_current_admin(request, db)
    return admin if admin is not None else _login_redirect(request, "/admin/login")


def _booking_query(db):
    return db.query(Booking).options(
        selectinload(Booking.allocations).selectinload(BookingEquipment.equipment),
        selectinload(Booking.history),
    )


def _booking_page_context(booking: Booking) -> dict:
    return {
        "booking": booking,
        "access_token": booking_access_token(booking.reference),
        "cancel_blocked": cancellation_block_reason(booking),
        "is_upcoming": booking.start_at >= utcnow(),
    }


def _booking_client_config(customer=None) -> dict:
    return {
        "timezone": settings.default_timezone,
        "minLeadHours": settings.min_lead_time_hours,
        "maxDaysAhead": settings.max_booking_days_ahead,
        "taxRate": settings.tax_rate,
        "depositRate": settings.deposit_rate,
        "holdHours": settings.pending_hold_hours,
        "customer": (
            {"name": customer.full_name or customer.username, "email": customer.email} if customer else None
        ),
    }


# ======================================================================= public
@router.get("/", response_class=HTMLResponse)
def index(request: Request, db: SessionDep):
    packages = list_packages(db, active_only=True)
    featured = [p for p in packages if p.is_featured]
    # always show one full row of three, topping up with other packages if needed
    featured += [p for p in packages if p not in featured]
    return render(request, "index.html", {"packages": packages, "featured": featured[:3]})


@router.get("/packages", response_class=HTMLResponse)
def packages_page(request: Request, db: SessionDep):
    packages = list_packages(db, active_only=True)
    present = {p.category.value for p in packages}
    categories = [c.value for c in PackageCategory if c.value in present]
    return render(request, "packages.html", {"packages": packages, "categories": categories})


@router.get("/packages/{slug}", response_class=HTMLResponse)
def package_detail_page(request: Request, slug: str, db: SessionDep):
    package = get_package(db, slug)
    if package is None:
        raise NotFoundError("That package doesn't exist or is no longer available.")
    others = [p for p in list_packages(db, active_only=True) if p.id != package.id][:3]
    return render(
        request,
        "package_detail.html",
        {"package": package, "addons": list_equipment(db, addons_only=True), "others": others},
    )


@router.get("/book", response_class=HTMLResponse)
def book_page(request: Request, db: SessionDep):
    customer = get_current_customer(request, db)
    return render(
        request,
        "book.html",
        {
            "packages": list_packages(db, active_only=True),
            "addons": list_equipment(db, addons_only=True),
            "package_slug": request.query_params.get("package") or "",
            "initial_date": request.query_params.get("date") or "",
            "booking_config": _booking_client_config(customer),
        },
    )


@router.get("/chat", response_class=HTMLResponse)
def chat_page(request: Request):
    return render(request, "chat.html")


@router.get("/booking/lookup", response_class=HTMLResponse)
def booking_lookup_page(request: Request):
    return render(request, "booking_lookup.html", {"reference": request.query_params.get("ref", "")})


@router.post("/booking/lookup", response_class=HTMLResponse)
def booking_lookup_submit(
    request: Request,
    db: SessionDep,
    reference: str = Form(..., max_length=24),
    email: str = Form(..., max_length=200),
):
    booking = db.query(Booking).where(Booking.reference == reference.strip().upper()).first()
    if booking is None or not verify_booking_access(booking, email=email):
        return render(
            request,
            "booking_lookup.html",
            {
                "reference": reference,
                "email": email,
                "error": "We couldn't find a booking with that reference and email. Please check both and try again.",
            },
            status_code=404,
        )
    return RedirectResponse(url=booking_manage_url(booking), status_code=303)


def _can_view_booking(request: Request, db, booking: Booking | None) -> bool:
    """Private link token, the owning customer, or any signed-in admin."""
    if booking is None:
        return False
    customer = get_current_customer(request, db)
    return (
        verify_booking_access(booking, token=request.query_params.get("t"))
        or (customer is not None and booking.customer_user_id == customer.id)
        or get_current_admin(request, db) is not None
    )


@router.get("/booking/{reference}/calendar.ics")
def booking_calendar_file(request: Request, reference: str, db: SessionDep):
    booking = db.query(Booking).where(Booking.reference == reference.strip().upper()).first()
    if not _can_view_booking(request, db, booking):
        raise NotFoundError("Booking not found")
    body = build_ics(booking, booking_manage_url(booking, absolute=True))
    return Response(
        content=body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{booking.reference}.ics"'},
    )


@router.get("/booking/{reference}", response_class=HTMLResponse)
def booking_status_page(request: Request, reference: str, db: SessionDep):
    booking = _booking_query(db).where(Booking.reference == reference.strip().upper()).first()
    if not _can_view_booking(request, db, booking):
        return render(
            request,
            "booking_lookup.html",
            {
                "reference": reference.upper(),
                "notice": "For your privacy, please confirm the email address used for this booking.",
            },
        )
    ctx = _booking_page_context(booking)
    ctx["just_created"] = request.query_params.get("new") == "1"
    return render(request, "booking_status.html", ctx)


# ===================================================================== customer
@router.get("/customer/login", response_class=HTMLResponse)
def customer_login_page(request: Request, db: SessionDep):
    next_url = _safe_next(request.query_params.get("next"), "/customer/dashboard")
    if get_current_customer(request, db):
        return RedirectResponse(url=next_url, status_code=302)
    return render(request, "customer/login.html", {"next_url": next_url})


@router.get("/customer/register", response_class=HTMLResponse)
def customer_register_page(request: Request, db: SessionDep):
    next_url = _safe_next(request.query_params.get("next"), "/customer/dashboard")
    if get_current_customer(request, db):
        return RedirectResponse(url=next_url, status_code=302)
    return render(request, "customer/register.html", {"next_url": next_url})


@router.get("/customer", response_class=HTMLResponse)
def customer_root():
    return RedirectResponse(url="/customer/dashboard", status_code=302)


@router.get("/customer/dashboard", response_class=HTMLResponse)
def customer_dashboard_page(request: Request, db: SessionDep):
    customer = _customer_or_redirect(request, db)
    if isinstance(customer, RedirectResponse):
        return customer
    bookings = _booking_query(db).where(Booking.customer_user_id == customer.id).order_by(Booking.start_at).all()
    home = customer_home(bookings, unread_messages=get_customer_unread_count(db, customer))
    next_event = home["next_event"]
    suggestions = []
    if not home["upcoming"]:
        booked = {b.package_id for b in home["rebook"]}
        suggestions = [p for p in list_packages(db, active_only=True) if p.id not in booked]
        suggestions = sorted(suggestions, key=lambda p: not p.is_featured)[:3]
    return render(
        request,
        "customer/dashboard.html",
        {
            "customer": customer,
            "home": home,
            "conversations": get_customer_conversations(db, customer, limit=3),
            "suggestions": suggestions,
            "next_calendar_url": (
                google_calendar_url(next_event, booking_manage_url(next_event, absolute=True)) if next_event else None
            ),
            "active_page": "dashboard",
        },
    )


_BOOKING_FILTERS = {
    "upcoming": "Upcoming",
    "past": "Past",
    "cancelled": "Cancelled",
    "all": "All",
}


@router.get("/customer/bookings", response_class=HTMLResponse)
def customer_bookings_page(request: Request, db: SessionDep):
    customer = _customer_or_redirect(request, db)
    if isinstance(customer, RedirectResponse):
        return customer
    current = request.query_params.get("show", "upcoming")
    if current not in _BOOKING_FILTERS:
        current = "upcoming"
    all_bookings = _booking_query(db).where(Booking.customer_user_id == customer.id).order_by(Booking.start_at).all()
    now = utcnow()
    inactive = (BookingStatus.CANCELLED, BookingStatus.REJECTED)
    groups = {
        "upcoming": [b for b in all_bookings if b.status not in inactive and b.end_at >= now],
        "past": [b for b in reversed(all_bookings) if b.status not in inactive and b.end_at < now],
        "cancelled": [b for b in reversed(all_bookings) if b.status in inactive],
        "all": list(reversed(all_bookings)),
    }
    return render(
        request,
        "customer/bookings.html",
        {
            "customer": customer,
            "bookings": groups[current],
            "counts": {k: len(v) for k, v in groups.items()},
            "filters": _BOOKING_FILTERS,
            "current": current,
            "active_page": "bookings",
        },
    )


@router.get("/customer/booking/{booking_id}", response_class=HTMLResponse)
def customer_booking_detail_page(request: Request, booking_id: int, db: SessionDep):
    customer = _customer_or_redirect(request, db)
    if isinstance(customer, RedirectResponse):
        return customer
    booking = _booking_query(db).where(Booking.id == booking_id, Booking.customer_user_id == customer.id).first()
    if booking is None:
        raise NotFoundError("We couldn't find that booking in your account.")
    ctx = _booking_page_context(booking)
    ctx.update(customer=customer, active_page="bookings")
    return render(request, "customer/booking_detail.html", ctx)


@router.get("/customer/payments", response_class=HTMLResponse)
def customer_payments_page(request: Request, db: SessionDep):
    customer = _customer_or_redirect(request, db)
    if isinstance(customer, RedirectResponse):
        return customer
    bookings = (
        _booking_query(db)
        .where(Booking.customer_user_id == customer.id, Booking.status.notin_([BookingStatus.REJECTED]))
        .order_by(Booking.start_at.desc())
        .all()
    )
    summary = customer_summary(bookings)
    return render(
        request,
        "customer/payments.html",
        {"customer": customer, "bookings": bookings, "summary": summary, "active_page": "payments"},
    )


@router.get("/customer/profile", response_class=HTMLResponse)
def customer_profile_page(request: Request, db: SessionDep):
    customer = _customer_or_redirect(request, db)
    if isinstance(customer, RedirectResponse):
        return customer
    return render(request, "customer/profile.html", {"customer": customer, "active_page": "profile"})


@router.get("/customer/messages", response_class=HTMLResponse)
def customer_messages_page(request: Request, db: SessionDep):
    customer = _customer_or_redirect(request, db)
    if isinstance(customer, RedirectResponse):
        return customer
    bookings = (
        db.execute(
            select(Booking.id, Booking.reference, Booking.package_name, Booking.event_date)
            .where(Booking.customer_user_id == customer.id)
            .order_by(Booking.start_at.desc())
        )
        .mappings()
        .all()
    )
    return render(
        request,
        "customer/messages.html",
        {
            "customer": customer,
            "bookings": [dict(b) for b in bookings],
            "preselect_booking": request.query_params.get("booking"),
            "active_page": "messages",
        },
    )


@router.get("/customer/messages/{conversation_id}", response_class=HTMLResponse)
def customer_message_detail_page(request: Request, conversation_id: int, db: SessionDep):
    customer = _customer_or_redirect(request, db)
    if isinstance(customer, RedirectResponse):
        return customer
    return render(
        request,
        "customer/message_detail.html",
        {"customer": customer, "conversation_id": conversation_id, "active_page": "messages"},
    )


@router.get("/customer/quotes", response_class=HTMLResponse)
def customer_quotes_page():
    """Quotes were never backed by an API; every booking already carries its quote."""
    return RedirectResponse(url="/customer/bookings", status_code=302)


# ======================================================================== admin
@router.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request, db: SessionDep):
    next_url = _safe_next(request.query_params.get("next"), "/admin/dashboard")
    if get_current_admin(request, db):
        return RedirectResponse(url=next_url, status_code=302)
    return render(request, "admin/login.html", {"next_url": next_url})


@router.get("/admin", response_class=HTMLResponse)
def admin_root_page():
    return RedirectResponse(url="/admin/dashboard", status_code=302)


@router.get("/admin/dashboard", response_class=HTMLResponse)
def admin_dashboard_page(request: Request, db: SessionDep):
    admin = _admin_or_redirect(request, db)
    if isinstance(admin, RedirectResponse):
        return admin
    overview = admin_overview(db)
    return render(
        request,
        "admin/dashboard.html",
        {"admin": admin, "active_page": "dashboard", "today": to_local(utcnow()).date(), **overview},
    )


def _admin_page(template: str, active: str):
    def page(request: Request, db: SessionDep):
        admin = _admin_or_redirect(request, db)
        if isinstance(admin, RedirectResponse):
            return admin
        return render(request, template, {"admin": admin, "active_page": active})

    page.__name__ = f"admin_{active}_page"
    return page


for _path, _template, _active in (
    ("/admin/bookings", "admin/bookings.html", "bookings"),
    ("/admin/schedule", "admin/schedule.html", "schedule"),
    ("/admin/customers", "admin/customers.html", "customers"),
    ("/admin/inventory", "admin/inventory.html", "inventory"),
    ("/admin/packages", "admin/packages.html", "packages"),
    ("/admin/promos", "admin/promos.html", "promos"),
    ("/admin/earnings", "admin/earnings.html", "earnings"),
    ("/admin/messages", "admin/messages.html", "messages"),
    ("/admin/profile", "admin/profile.html", "profile"),
):
    router.add_api_route(_path, _admin_page(_template, _active), methods=["GET"], response_class=HTMLResponse)


@router.get("/admin/messages/{conversation_id}", response_class=HTMLResponse)
def admin_message_detail_page(request: Request, conversation_id: int, db: SessionDep):
    admin = _admin_or_redirect(request, db)
    if isinstance(admin, RedirectResponse):
        return admin
    return render(
        request,
        "admin/message_detail.html",
        {"admin": admin, "conversation_id": conversation_id, "active_page": "messages"},
    )


@router.get("/admin/bookings/{booking_id}", response_class=HTMLResponse)
def admin_booking_detail_page(request: Request, booking_id: int, db: SessionDep):
    admin = _admin_or_redirect(request, db)
    if isinstance(admin, RedirectResponse):
        return admin
    booking = _booking_query(db).where(Booking.id == booking_id).first()
    if booking is None:
        raise NotFoundError("Booking not found")
    return render(
        request,
        "admin/booking_detail.html",
        {
            "admin": admin,
            "booking": booking,
            "allowed": [s.value for s in allowed_transitions(booking)],
            "manage_url": booking_manage_url(booking),
            "active_page": "bookings",
        },
    )
