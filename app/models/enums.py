"""Domain enumerations.

All enums are persisted as their ``value`` (lowercase string) rather than the
Python member name, so the database stays readable and portable.
"""

from __future__ import annotations

from enum import StrEnum


class EquipmentCategory(StrEnum):
    SPEAKER = "speaker"
    SUBWOOFER = "subwoofer"
    AMPLIFIER = "amplifier"
    MIXER = "mixer"
    MICROPHONE = "microphone"
    MONITOR = "monitor"
    LIGHTING = "lighting"
    MOVING_HEAD = "moving_head"
    LED_PANEL = "led_panel"
    STAGE = "stage"
    AV = "av"
    POWER = "power"
    EFFECT = "effect"
    ACCESSORY = "accessory"


class PackageCategory(StrEnum):
    ACOUSTIC = "acoustic"
    WEDDING = "wedding"
    CONCERT = "concert"
    DJ = "dj"
    CORPORATE = "corporate"
    PARTY = "party"
    FESTIVAL = "festival"


class PricingModel(StrEnum):
    FLAT = "flat"
    PER_GUEST = "per_guest"


class BookingStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class PaymentStatus(StrEnum):
    UNPAID = "unpaid"
    DEPOSIT_PAID = "deposit_paid"
    PARTIAL = "partial"
    PAID = "paid"
    REFUNDED = "refunded"
    OVERDUE = "overdue"


class BookingSource(StrEnum):
    WEB = "web"
    CHAT = "chat"
    ADMIN = "admin"
    PHONE = "phone"
    CUSTOMER_PORTAL = "customer_portal"


class DiscountType(StrEnum):
    PERCENT = "percent"
    FIXED = "fixed"


class AdminRole(StrEnum):
    ADMIN = "admin"
    STAFF = "staff"


class ChatRole(StrEnum):
    USER = "user"
    BOT = "bot"
    SYSTEM = "system"
    TOOL = "tool"


class BookingEventType(StrEnum):
    WEDDING = "wedding"
    CONCERT = "concert"
    CORPORATE = "corporate"
    PARTY = "party"
    DJ = "dj"
    FESTIVAL = "festival"
    SPEECH = "speech"
    OTHER = "other"


class ConversationStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    ARCHIVED = "archived"


class MessageSenderType(StrEnum):
    CUSTOMER = "customer"
    ADMIN = "admin"


#: Legal booking status transitions.  Enforced by the booking service.
ALLOWED_STATUS_TRANSITIONS: dict[BookingStatus, frozenset[BookingStatus]] = {
    BookingStatus.PENDING: frozenset({BookingStatus.CONFIRMED, BookingStatus.REJECTED, BookingStatus.CANCELLED}),
    BookingStatus.CONFIRMED: frozenset({BookingStatus.COMPLETED, BookingStatus.CANCELLED}),
    BookingStatus.REJECTED: frozenset(),
    BookingStatus.COMPLETED: frozenset(),
    BookingStatus.CANCELLED: frozenset(),
}

#: Statuses that reserve equipment inventory.
HOLDING_STATUSES: frozenset[BookingStatus] = frozenset({BookingStatus.PENDING, BookingStatus.CONFIRMED})
