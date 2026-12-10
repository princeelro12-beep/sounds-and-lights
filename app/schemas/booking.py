"""Booking request/response schemas."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from app.models.enums import (
    BookingEventType,
    BookingSource,
    BookingStatus,
    PaymentStatus,
)
from app.schemas.common import Money
from pydantic import BaseModel, ConfigDict, Field


class AddOnSelection(BaseModel):
    equipment_id: int
    quantity: int = 1


class ExtraSelection(BaseModel):
    label: str = Field(max_length=160)
    quantity: Decimal = Field(default=Decimal("1"))
    unit: str = Field(default="unit")
    unit_price: Decimal
    details: dict[str, Any] = {}


class BookingQuoteRequest(BaseModel):
    package_slug: str
    guest_count: int | None = None
    add_ons: list[AddOnSelection] = []
    extras: list[ExtraSelection] = []
    promo_code: str | None = None


class BookingCreate(BaseModel):
    package_slug: str
    event_date: date
    start_time: time
    end_time: time
    timezone: str = Field(default="America/New_York")
    event_type: BookingEventType = BookingEventType.OTHER
    guest_count: int | None = None
    venue_name: str | None = None
    venue_address: str | None = None
    venue_notes: str | None = None
    customer_name: str = Field(min_length=2, max_length=160)
    customer_email: str
    customer_phone: str | None = Field(default=None, max_length=40)
    customer_notes: str | None = None
    add_ons: list[AddOnSelection] = []
    extras: list[ExtraSelection] = []
    promo_code: str | None = None
    source: BookingSource = BookingSource.WEB
    chat_session_id: int | None = None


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

    model_config = ConfigDict(from_attributes=True)


class BookingUpdate(BaseModel):
    status: BookingStatus | None = None
    admin_notes: str | None = None
    cancel_reason: str | None = None
    customer_notes: str | None = None


class BookingPayment(BaseModel):
    payment_status: PaymentStatus | None = None
    deposit_amount: Decimal | None = None
    payment_notes: str | None = None


class BookingQuote(BaseModel):
    package_slug: str | None = None
    package_price: Money
    extras_total: Money = Money(Decimal("0"))
    delivery_fee: Money = Money(Decimal("0"))
    discount: Money = Money(Decimal("0"))
    tax_rate: Money
    tax_amount: Money
    total: Money
    deposit_amount: Money
    balance_due: Money
    breakdown: dict[str, Any]


class BookingCancelRequest(BaseModel):
    cancel_reason: str | None = None
