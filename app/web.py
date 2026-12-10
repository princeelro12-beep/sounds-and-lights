"""Shared Jinja2 environment: filters, globals and auth context for templates."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.core.config import BASE_DIR, settings
from app.core.time_utils import format_date_long, format_local, format_time12, to_local, utcnow

STATUS_LABELS = {
    "pending": "Awaiting approval",
    "confirmed": "Confirmed",
    "completed": "Completed",
    "cancelled": "Cancelled",
    "rejected": "Declined",
}
PAYMENT_LABELS = {
    "unpaid": "Unpaid",
    "deposit_paid": "Deposit paid",
    "partial": "Partially paid",
    "paid": "Paid in full",
    "refunded": "Refunded",
    "overdue": "Overdue",
}


def _enum_value(value) -> str:
    return getattr(value, "value", value) or ""


def _status_label(value) -> str:
    v = _enum_value(value)
    return STATUS_LABELS.get(v, v.replace("_", " ").title())


def _payment_label(value) -> str:
    v = _enum_value(value)
    return PAYMENT_LABELS.get(v, v.replace("_", " ").title())


CATEGORY_LABELS = {"dj": "DJ", "av": "AV", "led_panel": "LED panel", "moving_head": "Moving head"}


def _category_label(value) -> str:
    v = _enum_value(value)
    return CATEGORY_LABELS.get(v, v.replace("_", " ").capitalize())


def _local_datetime(value: datetime | None, tz: str | None = None) -> str:
    return format_local(value, tz) if value else ""


def _local_time(value: datetime | None, tz: str | None = None) -> str:
    return format_time12(to_local(value, tz)) if value else ""


def _local_date(value: datetime | date | None, tz: str | None = None) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        value = to_local(value, tz).date()
    return format_date_long(value)


def auth_context(request: Request) -> dict:
    """Expose the signed-in customer to every template (for the navbar).

    The customer is resolved by ``get_current_customer`` on the request's own
    DB session (a router-level dependency on all page routes) — this function
    never touches the database itself.
    """
    return {"current_customer": getattr(request.state, "current_customer", None)}


templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"), context_processors=[auth_context])
env = templates.env
env.filters.update(
    money=settings.format_money,
    date_long=format_date_long,
    time12=format_time12,
    local_datetime=_local_datetime,
    local_time=_local_time,
    local_date=_local_date,
    status_label=_status_label,
    payment_label=_payment_label,
    category_label=_category_label,
    enum=_enum_value,
)
env.globals.update(
    settings=settings,
    format_money=settings.format_money,
    status_labels=STATUS_LABELS,
    payment_labels=PAYMENT_LABELS,
    now=utcnow,
    local_now=lambda: to_local(utcnow()),
    deposit_percent=int(round(settings.deposit_rate * 100)),
    static_version="20261210",
)


def render(request: Request, name: str, context: dict | None = None, status_code: int = 200):
    ctx = {"request": request}
    if context:
        ctx.update(context)
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)
