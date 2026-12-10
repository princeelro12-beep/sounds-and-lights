"""Admin request/response schemas."""

from __future__ import annotations

from datetime import datetime

from app.models.enums import EquipmentCategory, PackageCategory, PricingModel
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1)


class AdminUserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str | None = None
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class AdminStats(BaseModel):
    total_bookings: int
    pending_bookings: int
    confirmed_bookings: int
    upcoming_events_7d: int
    revenue_month_to_date: float
    active_inventory_items: int


class AdminIndexOut(BaseModel):
    total_bookings: int
    pending_bookings: int
    total_customers: int
    total_packages: int
    total_inventory_items: int


# ------------------------------------------------------------------ equipment


class EquipmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    slug: str = Field(min_length=1, max_length=160)
    category: EquipmentCategory
    brand: str | None = None
    model_name: str | None = None
    description: str | None = None
    specs: dict = {}
    stock_quantity: int = Field(default=1, ge=0)
    unit_price: float = Field(default=0, ge=0)
    is_addon: bool = False
    addon_price: float = Field(default=0, ge=0)
    technician_hours: float = Field(default=0, ge=0)
    technician_rate: float = Field(default=0, ge=0)
    image_url: str | None = None
    is_active: bool = True


class EquipmentUpdate(BaseModel):
    name: str | None = None
    slug: str | None = None
    category: EquipmentCategory | None = None
    brand: str | None = None
    model_name: str | None = None
    description: str | None = None
    specs: dict | None = None
    stock_quantity: int | None = None
    unit_price: float | None = None
    is_addon: bool | None = None
    addon_price: float | None = None
    technician_hours: float | None = None
    technician_rate: float | None = None
    image_url: str | None = None
    is_active: bool | None = None


# ------------------------------------------------------------------- packages


class PackageItemCreate(BaseModel):
    equipment_id: int
    quantity: int = Field(default=1, ge=1)
    note: str | None = None


class PackageCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    slug: str = Field(min_length=1, max_length=160)
    tagline: str | None = None
    description: str | None = None
    category: PackageCategory
    pricing_model: PricingModel = PricingModel.FLAT
    base_price: float = Field(default=0, ge=0)
    per_guest_price: float = Field(default=0, ge=0)
    min_guests: int = Field(default=0, ge=0)
    max_guests: int | None = None
    setup_minutes: int = Field(default=60, ge=0)
    teardown_minutes: int = Field(default=60, ge=0)
    delivery_base_fee: float = Field(default=0, ge=0)
    delivery_per_km: float = Field(default=0, ge=0)
    deposit_rate: float | None = None
    image_url: str | None = None
    is_featured: bool = False
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0)
    items: list[PackageItemCreate] = []


class PackageUpdate(BaseModel):
    tagline: str | None = None
    description: str | None = None
    category: PackageCategory | None = None
    pricing_model: PricingModel | None = None
    base_price: float | None = None
    per_guest_price: float | None = None
    min_guests: int | None = None
    max_guests: int | None = None
    setup_minutes: int | None = None
    teardown_minutes: int | None = None
    delivery_base_fee: float | None = None
    delivery_per_km: float | None = None
    deposit_rate: float | None = None
    image_url: str | None = None
    is_featured: bool | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class PromoCodeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    description: str | None = None
    discount_type: str = "percent"
    value: float = Field(default=0, ge=0)
    min_subtotal: float = Field(default=0, ge=0)
    valid_from: str | None = None
    valid_to: str | None = None
    max_uses: int | None = None
    is_active: bool = True


class PromoCodeUpdate(BaseModel):
    description: str | None = None
    discount_type: str | None = None
    value: float | None = None
    min_subtotal: float | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    max_uses: int | None = None
    is_active: bool | None = None


class PromoCodeOut(BaseModel):
    id: int
    code: str
    description: str | None = None
    discount_type: str
    value: float
    min_subtotal: float
    valid_from: str | None = None
    valid_to: str | None = None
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
