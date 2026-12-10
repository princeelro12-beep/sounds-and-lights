"""Booking request/response schemas."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.config import settings
from app.core.time_utils import is_valid_timezone
from app.models.enums import (
    BookingEventType,
    BookingSource,
    BookingStatus,
    PaymentStatus,
)
from app.schemas.common import Money

MAX_ADDON_QTY = 50
MAX_GUESTS = 100_000


def _blank_to_none(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def normalize_ph_phone(value: str | None) -> str | None:
    """Normalise Philippine mobile numbers to E.164 (+63…); leave anything else as typed."""
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if digits.startswith("63") and len(digits) == 12:
        return "+" + digits
    if digits.startswith("09") and len(digits) == 11:
        return "+63" + digits[1:]
    if digits.startswith("9") and len(digits) == 10:
        return "+63" + digits
    return value


class AddOnSelection(BaseModel):
    equipment_id: int = Field(ge=1)
    quantity: int = Field(default=1, ge=1, le=MAX_ADDON_QTY)


class ExtraSelection(BaseModel):
    label: str = Field(min_length=1, max_length=160)
    quantity: Decimal = Field(default=Decimal("1"), gt=0, le=1000)
    unit: str = Field(default="unit", max_length=40)
    unit_price: Decimal = Field(ge=0, le=1_000_000)
    details: dict[str, Any] = {}


class BookingQuoteRequest(BaseModel):
    package_slug: str = Field(min_length=1, max_length=160)
    guest_count: int | None = Field(default=None, ge=1, le=MAX_GUESTS)
    add_ons: list[AddOnSelection] = Field(default_factory=list, max_length=30)
    extras: list[ExtraSelection] = Field(default_factory=list, max_length=20)
    promo_code: str | None = Field(default=None, max_length=40)

    @field_validator("promo_code", mode="before")
    @classmethod
    def _strip_promo(cls, v: Any) -> Any:
        return _blank_to_none(v)


class BookingCreate(BaseModel):
    package_slug: str = Field(min_length=1, max_length=160)
    event_date: date
    start_time: time
    end_time: time
    timezone: str = Field(default_factory=lambda: settings.default_timezone, max_length=64)
    event_type: BookingEventType = BookingEventType.OTHER
    guest_count: int | None = Field(default=None, ge=1, le=MAX_GUESTS)
    venue_name: str | None = Field(default=None, max_length=200)
    venue_address: str | None = Field(default=None, max_length=500)
    venue_notes: str | None = Field(default=None, max_length=2000)
    customer_name: str = Field(min_length=2, max_length=160)
    customer_email: EmailStr
    customer_phone: str | None = Field(default=None, max_length=40)
    customer_notes: str | None = Field(default=None, max_length=2000)
    add_ons: list[AddOnSelection] = Field(default_factory=list, max_length=30)
    extras: list[ExtraSelection] = Field(default_factory=list, max_length=20)
    promo_code: str | None = Field(default=None, max_length=40)
    source: BookingSource = BookingSource.WEB
    chat_session_id: int | None = None

    @field_validator(
        "venue_name", "venue_address", "venue_notes", "customer_notes", "promo_code", mode="before"
    )
    @classmethod
    def _strip_optional(cls, v: Any) -> Any:
        return _blank_to_none(v)

    @field_validator("customer_name", mode="before")
    @classmethod
    def _strip_name(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v

    @field_validator("customer_phone", mode="before")
    @classmethod
    def _normalize_phone(cls, v: str | None) -> str | None:
        return normalize_ph_phone(v)

    @field_validator("timezone", mode="before")
    @classmethod
    def _valid_timezone(cls, v: str | None) -> str:
        v = (v or "").strip()
        if not v:
            return settings.default_timezone
        if not is_valid_timezone(v):
            raise ValueError("Unknown timezone")
        return v


class BookingAddOnOut(BaseModel):
    id: int
    equipment_id: int
    equipment_name: str | None = None
    quantity: int
    unit_price: Money
    notes: str | None = None

    model_config = ConfigDict(from_attributes=True)


class BookingExtraOut(BaseModel):
    id: int
    label: str
    quantity: Decimal
    unit_price: Money
    unit: str
    details: dict[str, Any] = {}

    model_config = ConfigDict(from_attributes=True)


class BookingOut(BaseModel):
    id: int
    reference: str
    customer_name: str
    customer_email: str
    customer_phone: str | None = None
    package_id: int
    package_name: str
    package_price: Money
    event_date: date
    start_time: time
    end_time: time
    timezone: str
    start_at: datetime
    end_at: datetime
    hold_start_at: datetime
    hold_end_at: datetime
    event_type: BookingEventType
    guest_count: int | None = None
    venue_name: str | None = None
    venue_address: str | None = None
    venue_notes: str | None = None
    customer_notes: str | None = None
    subtotal: Money
    extras_total: Money
    delivery_fee: Money
    discount: Money
    tax_rate: Money
    tax_amount: Money
    total: Money
    promo_code: str | None = None
    status: BookingStatus
    payment_status: PaymentStatus
    deposit_amount: Money
    deposit_paid: bool
    deposit_paid_at: datetime | None = None
    balance_due: Money
    payment_notes: str | None = None
    hold_expires_at: datetime | None = None
    admin_notes: str | None = None
    cancel_reason: str | None = None
    source: BookingSource
    confirmed_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    add_ons: list[BookingAddOnOut] = []
    extras: list[BookingExtraOut] = []
    customer_user_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class BookingCreatedOut(BookingOut):
    """Response for a newly created booking: includes a private access token
    that lets the guest view/cancel the booking without an account."""

    access_token: str


class BookingUpdate(BaseModel):
    status: BookingStatus | None = None
    admin_notes: str | None = Field(default=None, max_length=2000)
    cancel_reason: str | None = Field(default=None, max_length=2000)
    customer_notes: str | None = Field(default=None, max_length=2000)


class BookingPayment(BaseModel):
    payment_status: PaymentStatus | None = None
    deposit_amount: Decimal | None = Field(default=None, ge=0)
    payment_notes: str | None = Field(default=None, max_length=2000)


class BookingQuote(BaseModel):
    package_slug: str | None = None
    package_price: Money
    extras_total: Money = Money(Decimal("0"))
    technician_total: Money = Money(Decimal("0"))
    delivery_fee: Money = Money(Decimal("0"))
    subtotal: Money = Money(Decimal("0"))
    discount: Money = Money(Decimal("0"))
    promo_code: str | None = None
    promo_valid: bool = False
    promo_message: str | None = None
    tax_rate: Money
    tax_amount: Money
    total: Money
    deposit_rate: Money = Money(Decimal("0"))
    deposit_amount: Money
    balance_due: Money
    breakdown: dict[str, Any]


class BookingCancelRequest(BaseModel):
    cancel_reason: str | None = Field(default=None, max_length=2000)
