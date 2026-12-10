"""Bookings, equipment allocations and the status audit trail."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time_utils import utcnow
from app.models.base import Base, TimestampMixin, enum_column
from app.models.enums import (
    BookingEventType,
    BookingSource,
    BookingStatus,
    PaymentStatus,
)
from app.models.types import UtcDateTime

if TYPE_CHECKING:  # pragma: no cover - type-only forward reference
    from app.models.equipment import Equipment

if TYPE_CHECKING:  # pragma: no cover
    from app.models.chat import ChatSession
    from app.models.customer import CustomerUser
    from app.models.package import Package


class Booking(Base, TimestampMixin):
    """A reservation request for one package on one date."""

    __tablename__ = "bookings"
    __table_args__ = (
        Index("ix_bookings_window", "hold_start_at", "hold_end_at"),
        Index("ix_bookings_status_start", "status", "start_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), nullable=False, unique=True, index=True)

    # ------------------------------------------------------------- customer
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    customer_phone: Mapped[str | None] = mapped_column(String(40))
    customer_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer_users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    customer_user: Mapped["CustomerUser | None"] = relationship(back_populates="bookings", lazy="joined")

    # --------------------------------------------------------------- package
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id", ondelete="RESTRICT"), nullable=False, index=True)
    #: snapshot so historic invoices survive catalog edits
    package_name: Mapped[str] = mapped_column(String(160), nullable=False)
    package_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))

    # ------------------------------------------------------------------ time
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="America/New_York")
    #: UTC instants of the actual event
    start_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False, index=True)
    end_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)
    #: UTC instants of the inventory hold (event +/- setup & teardown)
    hold_start_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)
    hold_end_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)

    # ----------------------------------------------------------------- event
    event_type: Mapped[BookingEventType] = mapped_column(
        enum_column(BookingEventType),
        default=BookingEventType.OTHER,
        nullable=False,
        index=True,
    )
    guest_count: Mapped[int | None] = mapped_column(Integer)
    venue_name: Mapped[str | None] = mapped_column(String(200))
    venue_address: Mapped[str | None] = mapped_column(Text)
    venue_notes: Mapped[str | None] = mapped_column(Text)
    customer_notes: Mapped[str | None] = mapped_column(Text)

    # ----------------------------------------------------------------- money
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    extras_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    delivery_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    discount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4), default=Decimal("0.0000"))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))

    promo_code: Mapped[str | None] = mapped_column(String(40))
    promo_id: Mapped[int | None] = mapped_column(ForeignKey("promo_codes.id", ondelete="SET NULL"))

    # ---------------------------------------------------------------- status
    status: Mapped[BookingStatus] = mapped_column(
        enum_column(BookingStatus),
        default=BookingStatus.PENDING,
        nullable=False,
        index=True,
    )
    payment_status: Mapped[PaymentStatus] = mapped_column(
        enum_column(PaymentStatus),
        default=PaymentStatus.UNPAID,
        nullable=False,
        index=True,
    )
    deposit_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    deposit_paid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deposit_paid_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    balance_due: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    payment_notes: Mapped[str | None] = mapped_column(Text)

    #: PENDING bookings hold stock until this moment
    hold_expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), index=True)

    admin_notes: Mapped[str | None] = mapped_column(Text)
    cancel_reason: Mapped[str | None] = mapped_column(Text)

    source: Mapped[BookingSource] = mapped_column(
        enum_column(BookingSource),
        default=BookingSource.WEB,
        nullable=False,
        index=True,
    )
    chat_session_id: Mapped[int | None] = mapped_column(ForeignKey("chat_sessions.id", ondelete="SET NULL"), index=True)

    confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    cancelled_at: Mapped[datetime | None] = mapped_column(UtcDateTime())

    package: Mapped["Package"] = relationship(lazy="joined")
    allocations: Mapped[list["BookingEquipment"]] = relationship(
        back_populates="booking",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    history: Mapped[list["BookingStatusHistory"]] = relationship(
        back_populates="booking",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="BookingStatusHistory.id",
    )
    add_ons: Mapped[list["BookingAddOn"]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by="BookingAddOn.id",
    )
    extras: Mapped[list["BookingExtra"]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by="BookingExtra.id",
    )
    chat_session: Mapped["ChatSession | None"] = relationship(lazy="selectin")

    @property
    def is_active(self) -> bool:
        """True while the booking still reserves equipment."""
        return self.status in (BookingStatus.PENDING, BookingStatus.CONFIRMED)

    @property
    def amount_paid(self) -> Decimal:
        total = self.total or Decimal("0")
        balance = self.balance_due if self.balance_due is not None else total
        return max(Decimal("0"), total - balance)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Booking {self.reference} {self.status.value}>"


class BookingEquipment(Base):
    """Allocation of one equipment type to one booking for a time window.

    This table is the occupancy ledger: the availability service sums
    overlapping allocations per equipment and compares them to stock.
    """

    __tablename__ = "booking_equipment"
    __table_args__ = (
        UniqueConstraint("booking_id", "equipment_id", name="uq_booking_equipment"),
        Index("ix_booking_equipment_lookup", "equipment_id", "start_at", "end_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    equipment_id: Mapped[int] = mapped_column(
        ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    start_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)
    end_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)

    booking: Mapped["Booking"] = relationship(back_populates="allocations")
    equipment: Mapped["Equipment"] = relationship(lazy="joined")


class BookingStatusHistory(Base):
    """Immutable audit trail of every status transition."""

    __tablename__ = "booking_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status: Mapped[BookingStatus | None] = mapped_column(enum_column(BookingStatus))
    to_status: Mapped[BookingStatus] = mapped_column(enum_column(BookingStatus), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    changed_by: Mapped[str | None] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow, nullable=False)

    booking: Mapped["Booking"] = relationship(back_populates="history")


class BookingAddOn(Base):
    """Extra equipment a customer attached to a booking."""

    __tablename__ = "booking_add_ons"
    __table_args__ = (UniqueConstraint("booking_id", "equipment_id", name="uq_booking_addon"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    equipment_id: Mapped[int] = mapped_column(
        ForeignKey("equipment.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    notes: Mapped[str | None] = mapped_column(String(255))

    equipment: Mapped["Equipment"] = relationship(lazy="joined")

    @property
    def equipment_name(self) -> str | None:
        return self.equipment.name if self.equipment else None

    @property
    def line_total(self) -> Decimal:
        return (self.unit_price or Decimal("0")) * (self.quantity or 0)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<BookingAddOn equipment={self.equipment_id} x{self.quantity}>"


class BookingExtra(Base):
    """Non-equipment extras (crew, transport, generator hours)."""

    __tablename__ = "booking_extras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("1.00"))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    unit: Mapped[str] = mapped_column(String(40), default="unit")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
