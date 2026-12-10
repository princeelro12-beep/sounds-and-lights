"""Rental packages and their component equipment."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, enum_column
from app.models.enums import PackageCategory, PricingModel

if TYPE_CHECKING:  # pragma: no cover
    from app.models.equipment import Equipment


class Package(Base, TimestampMixin):
    """A curated bundle such as *Acoustic Set* or *Major Concert Setup*.

    A package never owns availability itself — it inherits it by expanding
    into its :class:`PackageItem` components.  Two different packages that
    share a subwoofer pool therefore collide correctly.
    """

    __tablename__ = "packages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    tagline: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[PackageCategory] = mapped_column(enum_column(PackageCategory), nullable=False, index=True)

    pricing_model: Mapped[PricingModel] = mapped_column(
        enum_column(PricingModel), default=PricingModel.FLAT, nullable=False
    )
    base_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    per_guest_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    min_guests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_guests: Mapped[int | None] = mapped_column(Integer)

    #: load-in / load-out buffer; inventory is held for this long around the event
    setup_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    teardown_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)

    delivery_base_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    delivery_per_km: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))

    image_url: Mapped[str | None] = mapped_column(String(500))
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deposit_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), default=None)

    items: Mapped[list["PackageItem"]] = relationship(
        back_populates="package",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Package {self.name}>"


class PackageItem(Base):
    """One component line of a package."""

    __tablename__ = "package_items"
    __table_args__ = (UniqueConstraint("package_id", "equipment_id", name="uq_package_equipment"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id", ondelete="CASCADE"), nullable=False, index=True)
    equipment_id: Mapped[int] = mapped_column(
        ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255))

    package: Mapped["Package"] = relationship(back_populates="items")
    equipment: Mapped["Equipment"] = relationship(back_populates="package_items")
