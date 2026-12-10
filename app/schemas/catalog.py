"""Catalog request/response schemas."""

from __future__ import annotations

from typing import Any

from app.models.enums import EquipmentCategory, PackageCategory, PricingModel
from app.schemas.common import Money
from pydantic import BaseModel, ConfigDict


class EquipmentOut(BaseModel):
    id: int
    name: str
    slug: str
    category: EquipmentCategory
    brand: str | None = None
    model_name: str | None = None
    description: str | None = None
    specs: dict[str, Any] = {}
    stock_quantity: int
    unit_price: Money
    is_addon: bool = False
    addon_price: Money
    technician_hours: Money
    technician_rate: Money
    image_url: str | None = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class PackageItemOut(BaseModel):
    id: int
    equipment_id: int
    equipment: EquipmentOut | None = None
    quantity: int
    note: str | None = None

    model_config = ConfigDict(from_attributes=True)


class PackageOut(BaseModel):
    id: int
    name: str
    slug: str
    tagline: str | None = None
    description: str | None = None
    category: PackageCategory
    pricing_model: PricingModel
    base_price: Money
    per_guest_price: Money
    min_guests: int
    max_guests: int | None = None
    setup_minutes: int
    teardown_minutes: int
    delivery_base_fee: Money
    delivery_per_km: Money
    deposit_rate: Money | None = None
    image_url: str | None = None
    is_featured: bool
    is_active: bool
    sort_order: int

    model_config = ConfigDict(from_attributes=True)


class PackageDetail(PackageOut):
    items: list[PackageItemOut] = []


class PackageListParams(BaseModel):
    category: PackageCategory | None = None
    featured: bool | None = None
    active_only: bool = True


# --------------------------------------------------------------------- availability


class AvailabilityProbe(BaseModel):
    package_slug: str
    event_date: str  # YYYY-MM-DD
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    timezone: str | None = None


class EquipmentConflict(BaseModel):
    equipment_id: int
    name: str
    required_quantity: int
    available_quantity: int
    conflicting_bookings: list[str] = []


class AvailabilityResult(BaseModel):
    available: bool
    conflicts: list[EquipmentConflict] = []
    alternatives: list[PackageOut] = []
