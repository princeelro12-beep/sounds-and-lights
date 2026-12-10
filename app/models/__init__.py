"""ORM model package.

Importing this module registers every mapper on :class:`app.core.database.Base`.
"""

from app.models.admin import AdminUser
from app.models.base import Base, TimestampMixin, enum_column
from app.models.booking import (
    Booking,
    BookingAddOn,
    BookingEquipment,
    BookingExtra,
    BookingStatusHistory,
)
from app.models.chat import ChatMessage, ChatSession
from app.models.customer import CustomerUser
from app.models.enums import (
    AdminRole,
    BookingEventType,
    BookingSource,
    BookingStatus,
    ChatRole,
    DiscountType,
    EquipmentCategory,
    PackageCategory,
    PaymentStatus,
    PricingModel,
)
from app.models.equipment import Equipment
from app.models.package import Package, PackageItem
from app.models.promo import PromoCode
from app.models.types import UtcDateTime

__all__ = [
    "AdminRole",
    "AdminUser",
    "Base",
    "Booking",
    "BookingAddOn",
    "BookingEquipment",
    "BookingExtra",
    "BookingEventType",
    "BookingSource",
    "BookingStatus",
    "BookingStatusHistory",
    "ChatMessage",
    "ChatRole",
    "ChatSession",
    "CustomerUser",
    "DiscountType",
    "Equipment",
    "EquipmentCategory",
    "Package",
    "PackageCategory",
    "PackageItem",
    "PaymentStatus",
    "PricingModel",
    "PromoCode",
    "TimestampMixin",
    "UtcDateTime",
    "enum_column",
]
