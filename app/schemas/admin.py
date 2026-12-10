"""Admin request/response schemas."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.enums import DiscountType, EquipmentCategory, PackageCategory, PricingModel


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:150] or "item"


def _blank_to_none(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1)


class AdminUserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str | None = None
    profile_image_url: str | None = None
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class AdminProfileOut(AdminUserOut):
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AdminUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=160)
    email: EmailStr | None = None
    profile_image_url: str | None = Field(default=None, max_length=500)


class AdminChangePassword(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=200)


class AdminStats(BaseModel):
    total_bookings: int
    pending_bookings: int
    confirmed_bookings: int
    upcoming_events_7d: int
    revenue_month_to_date: float
    active_inventory_items: int


# ------------------------------------------------------------------- earnings


class EarningsSummary(BaseModel):
    total_revenue: float
    revenue_this_period: float
    confirmed_bookings: int
    completed_bookings: int
    pending_payments: float
    overdue_payments: float
    collected: float = 0
    average_booking_value: float = 0


class RevenueByPeriod(BaseModel):
    period: str
    revenue: float
    bookings_count: int


class RevenueByPackage(BaseModel):
    package_id: int
    package_name: str
    total_revenue: float
    bookings_count: int


class PaymentStatusBreakdown(BaseModel):
    paid: float
    deposit_paid: float
    unpaid: float
    overdue: float
    paid_count: int
    deposit_paid_count: int
    unpaid_count: int
    overdue_count: int


class UpcomingRevenue(BaseModel):
    booking_id: int
    reference: str
    customer_name: str
    package_name: str
    event_date: str
    total: float
    payment_status: str
    balance_due: float


class EarningsOut(BaseModel):
    summary: EarningsSummary
    revenue_by_day: list[RevenueByPeriod]
    revenue_by_week: list[RevenueByPeriod]
    revenue_by_month: list[RevenueByPeriod]
    revenue_by_package: list[RevenueByPackage]
    payment_breakdown: PaymentStatusBreakdown
    upcoming_revenue: list[UpcomingRevenue]


class AdminIndexOut(BaseModel):
    total_bookings: int
    pending_bookings: int
    total_customers: int
    total_packages: int
    total_inventory_items: int


# ------------------------------------------------------------------ equipment


class EquipmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    slug: str | None = Field(default=None, max_length=160)
    category: EquipmentCategory
    brand: str | None = Field(default=None, max_length=120)
    model_name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    specs: dict = {}
    stock_quantity: int = Field(default=1, ge=0, le=100_000)
    unit_price: Decimal = Field(default=Decimal("0"), ge=0)
    is_addon: bool = False
    addon_price: Decimal = Field(default=Decimal("0"), ge=0)
    technician_hours: Decimal = Field(default=Decimal("0"), ge=0)
    technician_rate: Decimal = Field(default=Decimal("0"), ge=0)
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool = True

    @field_validator("slug", mode="before")
    @classmethod
    def _slug(cls, v: Any) -> Any:
        v = _blank_to_none(v)
        return slugify(v) if v else None

    @field_validator("brand", "model_name", "description", "image_url", mode="before")
    @classmethod
    def _strip(cls, v: Any) -> Any:
        return _blank_to_none(v)


class EquipmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    slug: str | None = Field(default=None, max_length=160)
    category: EquipmentCategory | None = None
    brand: str | None = Field(default=None, max_length=120)
    model_name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    specs: dict | None = None
    stock_quantity: int | None = Field(default=None, ge=0, le=100_000)
    unit_price: Decimal | None = Field(default=None, ge=0)
    is_addon: bool | None = None
    addon_price: Decimal | None = Field(default=None, ge=0)
    technician_hours: Decimal | None = Field(default=None, ge=0)
    technician_rate: Decimal | None = Field(default=None, ge=0)
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None

    @field_validator("slug", mode="before")
    @classmethod
    def _slug(cls, v: Any) -> Any:
        v = _blank_to_none(v)
        return slugify(v) if v else None


# ------------------------------------------------------------------- packages


class PackageItemCreate(BaseModel):
    equipment_id: int = Field(ge=1)
    quantity: int = Field(default=1, ge=1, le=1000)
    note: str | None = Field(default=None, max_length=255)


class _PackageRules(BaseModel):
    @model_validator(mode="after")
    def _guest_range(self):
        min_g = getattr(self, "min_guests", None)
        max_g = getattr(self, "max_guests", None)
        if min_g is not None and max_g is not None and max_g < min_g:
            raise ValueError("Max guests must be greater than or equal to min guests")
        items = getattr(self, "items", None)
        if items:
            ids = [i.equipment_id for i in items]
            if len(ids) != len(set(ids)):
                raise ValueError("Each equipment item can only appear once in a package")
        return self


class PackageCreate(_PackageRules):
    name: str = Field(min_length=1, max_length=160)
    slug: str | None = Field(default=None, max_length=160)
    tagline: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    category: PackageCategory
    pricing_model: PricingModel = PricingModel.FLAT
    base_price: Decimal = Field(default=Decimal("0"), ge=0)
    per_guest_price: Decimal = Field(default=Decimal("0"), ge=0)
    min_guests: int = Field(default=0, ge=0)
    max_guests: int | None = Field(default=None, ge=1)
    setup_minutes: int = Field(default=60, ge=0, le=24 * 60)
    teardown_minutes: int = Field(default=60, ge=0, le=24 * 60)
    delivery_base_fee: Decimal = Field(default=Decimal("0"), ge=0)
    delivery_per_km: Decimal = Field(default=Decimal("0"), ge=0)
    deposit_rate: Decimal | None = Field(default=None, ge=0, le=1)
    image_url: str | None = Field(default=None, max_length=500)
    is_featured: bool = False
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0)
    items: list[PackageItemCreate] = []

    @field_validator("slug", mode="before")
    @classmethod
    def _slug(cls, v: Any) -> Any:
        v = _blank_to_none(v)
        return slugify(v) if v else None


class PackageUpdate(_PackageRules):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    tagline: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    category: PackageCategory | None = None
    pricing_model: PricingModel | None = None
    base_price: Decimal | None = Field(default=None, ge=0)
    per_guest_price: Decimal | None = Field(default=None, ge=0)
    min_guests: int | None = Field(default=None, ge=0)
    max_guests: int | None = Field(default=None, ge=1)
    setup_minutes: int | None = Field(default=None, ge=0, le=24 * 60)
    teardown_minutes: int | None = Field(default=None, ge=0, le=24 * 60)
    delivery_base_fee: Decimal | None = Field(default=None, ge=0)
    delivery_per_km: Decimal | None = Field(default=None, ge=0)
    deposit_rate: Decimal | None = Field(default=None, ge=0, le=1)
    image_url: str | None = Field(default=None, max_length=500)
    is_featured: bool | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)
    #: when provided, replaces the package's component list
    items: list[PackageItemCreate] | None = None


# --------------------------------------------------------------------- promos


class PromoCodeCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    description: str | None = Field(default=None, max_length=255)
    discount_type: DiscountType = DiscountType.PERCENT
    value: Decimal = Field(default=Decimal("0"), gt=0)
    min_subtotal: Decimal = Field(default=Decimal("0"), ge=0)
    valid_from: date | None = None
    valid_to: date | None = None
    max_uses: int | None = Field(default=None, ge=1)
    is_active: bool = True

    @field_validator("valid_from", "valid_to", "description", mode="before")
    @classmethod
    def _blank(cls, v: Any) -> Any:
        return _blank_to_none(v)

    @model_validator(mode="after")
    def _rules(self):
        if self.discount_type == DiscountType.PERCENT and self.value > 100:
            raise ValueError("A percentage discount can't be more than 100%")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("'Valid to' must be on or after 'valid from'")
        return self


class PromoCodeUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    description: str | None = Field(default=None, max_length=255)
    discount_type: DiscountType | None = None
    value: Decimal | None = Field(default=None, gt=0)
    min_subtotal: Decimal | None = Field(default=None, ge=0)
    valid_from: date | None = None
    valid_to: date | None = None
    max_uses: int | None = Field(default=None, ge=1)
    is_active: bool | None = None

    @field_validator("valid_from", "valid_to", "description", mode="before")
    @classmethod
    def _blank(cls, v: Any) -> Any:
        return _blank_to_none(v)


class PromoCodeOut(BaseModel):
    id: int
    code: str
    description: str | None = None
    discount_type: str
    value: float
    min_subtotal: float
    valid_from: date | None = None
    valid_to: date | None = None
    max_uses: int | None = None
    uses_count: int
    is_active: bool
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------- customers


class CustomerOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str | None = None
    is_active: bool
    is_verified: bool
    booking_count: int = 0
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class CustomerUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=160)
    email: EmailStr | None = None
    is_active: bool | None = None
    is_verified: bool | None = None
