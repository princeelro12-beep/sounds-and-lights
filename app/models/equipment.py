"""Equipment inventory.

Each row is a *stock unit group*: ``stock_quantity`` identical units are owned
and can be rented independently.  ``booking_equipment`` rows consume from that
pool, which is how double-booking is prevented.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, enum_column
from app.models.enums import EquipmentCategory

if TYPE_CHECKING:  # pragma: no cover
    from app.models.package import PackageItem


class Equipment(Base, TimestampMixin):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    category: Mapped[EquipmentCategory] = mapped_column(enum_column(EquipmentCategory), nullable=False, index=True)
    brand: Mapped[str | None] = mapped_column(String(120))
    model_name: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    specs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    #: how many identical units exist in the warehouse
    stock_quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    #: internal per-unit value used for damage/valuation reporting
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))

    #: add-ons are optional extras customers may attach to any package
    is_addon: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    addon_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    #: optional crew required to operate this item (hours x rate)
    technician_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"))
    technician_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))

    image_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    package_items: Mapped[list["PackageItem"]] = relationship(
        back_populates="equipment",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Equipment {self.name} x{self.stock_quantity}>"
