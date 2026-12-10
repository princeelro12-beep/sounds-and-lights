"""Customer-Admin messaging system."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time_utils import utcnow
from app.models.base import Base, TimestampMixin, enum_column
from app.models.enums import ConversationStatus, MessageSenderType

if TYPE_CHECKING:  # pragma: no cover - type-only forward reference
    from app.models.admin import AdminUser
    from app.models.booking import Booking
    from app.models.customer import CustomerUser


class Conversation(Base, TimestampMixin):
    """A conversation thread between a customer and admin."""

    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_customer_status", "customer_user_id", "status"),
        Index("ix_conversations_admin_status", "admin_user_id", "status"),
        Index("ix_conversations_booking", "booking_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[ConversationStatus] = mapped_column(
        enum_column(ConversationStatus),
        default=ConversationStatus.OPEN,
        nullable=False,
        index=True,
    )

    # Participants
    customer_user_id: Mapped[int] = mapped_column(
        ForeignKey("customer_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    admin_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Optional booking linkage
    booking_id: Mapped[int | None] = mapped_column(
        ForeignKey("bookings.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Last message preview for list views
    last_message_preview: Mapped[str | None] = mapped_column(String(500))
    last_message_at: Mapped[datetime] = mapped_column(default=utcnow, nullable=False, index=True)

    # Unread counts for badges
    customer_unread_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    admin_unread_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    customer: Mapped["CustomerUser"] = relationship(lazy="joined")
    admin: Mapped["AdminUser | None"] = relationship(lazy="joined")
    booking: Mapped["Booking | None"] = relationship(lazy="joined")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Message.id",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Conversation {self.id}: {self.subject[:30]}>"


class Message(Base, TimestampMixin):
    """A single message within a conversation."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_type: Mapped[MessageSenderType] = mapped_column(
        enum_column(MessageSenderType), nullable=False
    )
    sender_id: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(default=False, nullable=False)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Message {self.id} from {self.sender_type.value}>"