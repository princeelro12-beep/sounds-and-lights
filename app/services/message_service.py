"""Message service for customer-admin conversations."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.time_utils import utcnow
from app.models.admin import AdminUser
from app.models.booking import Booking
from app.models.customer import CustomerUser
from app.models.enums import ConversationStatus, MessageSenderType
from app.models.message import Conversation, Message
from app.schemas.message import ConversationCreate, MessageCreate


# =============================================================================
# Serialization Helpers
# =============================================================================

def _serialize_message(message: Message) -> dict:
    """Build MessageOut-compatible dict with sender_name."""
    sender_name = "Unknown"
    if message.sender_type == MessageSenderType.CUSTOMER and message.conversation and message.conversation.customer:
        sender_name = message.conversation.customer.full_name or message.conversation.customer.username
    elif message.sender_type == MessageSenderType.ADMIN and message.conversation and message.conversation.admin:
        sender_name = message.conversation.admin.username
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "sender_type": message.sender_type,
        "sender_id": message.sender_id,
        "sender_name": sender_name,
        "content": message.content,
        "is_read": message.is_read,
        "created_at": message.created_at,
    }


def _serialize_conversation(conversation: Conversation, for_customer: bool = True) -> dict:
    """Build ConversationOut-compatible dict with all computed fields."""
    return {
        "id": conversation.id,
        "subject": conversation.subject,
        "status": conversation.status,
        "booking_id": conversation.booking_id,
        "booking_reference": conversation.booking.reference if conversation.booking else None,
        "last_message_preview": conversation.last_message_preview,
        "last_message_at": conversation.last_message_at,
        "unread_count": conversation.customer_unread_count if for_customer else conversation.admin_unread_count,
        "customer_name": (
            (conversation.customer.full_name or conversation.customer.username) if conversation.customer else None
        ),
        "admin_name": conversation.admin.username if conversation.admin else None,
    }


def _serialize_conversation_detail(conversation: Conversation, for_customer: bool = True) -> dict:
    """Build ConversationDetailOut-compatible dict with messages."""
    base = _serialize_conversation(conversation, for_customer)
    base["messages"] = [_serialize_message(m) for m in conversation.messages]
    return base


# =============================================================================
# Core Service Functions
# =============================================================================

def create_conversation(
    session: Session,
    customer: CustomerUser,
    data: ConversationCreate,
) -> dict:
    """Create a new conversation started by a customer. Returns serialized detail."""
    booking = None
    if data.booking_id:
        booking = session.get(Booking, data.booking_id)
        if booking and booking.customer_user_id != customer.id:
            booking = None  # Ignore if booking doesn't belong to customer

    conversation = Conversation(
        subject=data.subject,
        customer_user_id=customer.id,
        booking_id=booking.id if booking else None,
        status=ConversationStatus.OPEN,
        last_message_preview=data.content[:100],
        last_message_at=utcnow(),
        customer_unread_count=0,
        admin_unread_count=1,  # Admin has unread message
    )
    session.add(conversation)
    session.flush()

    # Create initial message
    message = Message(
        conversation_id=conversation.id,
        sender_type=MessageSenderType.CUSTOMER,
        sender_id=customer.id,
        content=data.content,
        is_read=False,
    )
    session.add(message)
    session.flush()

    # Reload with relationships for serialization
    session.refresh(conversation, ["booking", "customer", "admin", "messages"])
    return _serialize_conversation_detail(conversation, for_customer=True)


def customer_reply(
    session: Session,
    conversation: Conversation,
    customer: CustomerUser,
    data: MessageCreate,
) -> dict:
    """Customer replies to an existing conversation. Returns serialized detail."""
    if conversation.customer_user_id != customer.id:
        raise ValueError("Not authorized to reply to this conversation")

    if conversation.status == ConversationStatus.CLOSED:
        conversation.status = ConversationStatus.OPEN

    conversation.admin_unread_count += 1
    conversation.last_message_preview = data.content[:100]
    conversation.last_message_at = utcnow()

    message = Message(
        conversation_id=conversation.id,
        sender_type=MessageSenderType.CUSTOMER,
        sender_id=customer.id,
        content=data.content,
        is_read=False,
    )
    session.add(message)
    session.flush()

    session.refresh(conversation, ["booking", "customer", "admin", "messages"])
    return _serialize_conversation_detail(conversation, for_customer=True)


def admin_reply(
    session: Session,
    conversation: Conversation,
    admin: AdminUser,
    data: MessageCreate,
) -> dict:
    """Admin replies to a conversation. Returns serialized detail."""
    conversation.customer_unread_count += 1
    conversation.last_message_preview = data.content[:100]
    conversation.last_message_at = utcnow()

    # Assign admin if not already assigned
    if conversation.admin_user_id is None:
        conversation.admin_user_id = admin.id

    message = Message(
        conversation_id=conversation.id,
        sender_type=MessageSenderType.ADMIN,
        sender_id=admin.id,
        content=data.content,
        is_read=False,
    )
    session.add(message)
    session.flush()

    session.refresh(conversation, ["booking", "customer", "admin", "messages"])
    return _serialize_conversation_detail(conversation, for_customer=False)


def update_conversation_status(
    session: Session,
    conversation: Conversation,
    status: ConversationStatus,
) -> Conversation:
    """Update conversation status."""
    conversation.status = status
    session.flush()
    return conversation


def mark_as_read(
    session: Session,
    conversation: Conversation,
    user_type: str,  # "customer" or "admin"
) -> Conversation:
    """Mark all messages in conversation as read for a user type."""
    if user_type == "customer":
        conversation.customer_unread_count = 0
        messages = session.scalars(
            select(Message).where(
                Message.conversation_id == conversation.id,
                Message.sender_type == MessageSenderType.ADMIN,
                Message.is_read == False,  # noqa: E712
            )
        ).all()
    else:
        conversation.admin_unread_count = 0
        messages = session.scalars(
            select(Message).where(
                Message.conversation_id == conversation.id,
                Message.sender_type == MessageSenderType.CUSTOMER,
                Message.is_read == False,  # noqa: E712
            )
        ).all()

    for msg in messages:
        msg.is_read = True

    session.flush()
    return conversation


def get_customer_conversations(
    session: Session,
    customer: CustomerUser,
    status: Optional[ConversationStatus] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """Get conversations for a customer. Returns serialized list."""
    stmt = (
        select(Conversation)
        .where(Conversation.customer_user_id == customer.id)
        .options(
            selectinload(Conversation.booking), selectinload(Conversation.admin), selectinload(Conversation.customer)
        )
        .order_by(desc(Conversation.last_message_at))
        .limit(limit)
        .offset(offset)
    )
    if status:
        stmt = stmt.where(Conversation.status == status)
    conversations = session.scalars(stmt).all()
    return [_serialize_conversation(c, for_customer=True) for c in conversations]


def get_admin_conversations(
    session: Session,
    admin: Optional[AdminUser] = None,
    status: Optional[ConversationStatus] = None,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """Get conversations for admin (all or assigned). Returns serialized list."""
    stmt = (
        select(Conversation)
        .options(
            selectinload(Conversation.customer), selectinload(Conversation.booking), selectinload(Conversation.admin)
        )
        .order_by(desc(Conversation.last_message_at))
        .limit(limit)
        .offset(offset)
    )

    if admin:
        stmt = stmt.where(
            or_(Conversation.admin_user_id == admin.id, Conversation.admin_user_id.is_(None))
        )

    if status:
        stmt = stmt.where(Conversation.status == status)

    if search:
        like = f"%{search}%"
        stmt = stmt.join(CustomerUser).where(
            or_(
                CustomerUser.username.ilike(like),
                CustomerUser.email.ilike(like),
                CustomerUser.full_name.ilike(like),
                Conversation.subject.ilike(like),
            )
        )

    conversations = session.scalars(stmt).all()
    return [_serialize_conversation(c, for_customer=False) for c in conversations]


def get_conversation_detail(
    session: Session,
    conversation_id: int,
    customer: Optional[CustomerUser] = None,
    admin: Optional[AdminUser] = None,
) -> Optional[dict]:
    """Get conversation with messages for detail view. Returns serialized detail or None."""
    stmt = (
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(
            selectinload(Conversation.messages),
            selectinload(Conversation.customer),
            selectinload(Conversation.admin),
            selectinload(Conversation.booking),
        )
    )
    conversation = session.scalars(stmt).first()

    if not conversation:
        return None

    # Authorization check
    if customer and conversation.customer_user_id != customer.id:
        return None
    if admin and conversation.admin_user_id is not None and conversation.admin_user_id != admin.id:
        return None

    for_customer = customer is not None
    return _serialize_conversation_detail(conversation, for_customer=for_customer)


def get_admin_unread_count(session: Session, admin: Optional[AdminUser] = None) -> int:
    """Get total unread count for admin."""
    stmt = select(func.sum(Conversation.admin_unread_count))
    if admin:
        stmt = stmt.where(
            or_(Conversation.admin_user_id == admin.id, Conversation.admin_user_id.is_(None))
        )
    return int(session.scalar(stmt) or 0)


def get_customer_unread_count(session: Session, customer: CustomerUser) -> int:
    """Get total unread count for customer."""
    stmt = select(func.sum(Conversation.customer_unread_count)).where(
        Conversation.customer_user_id == customer.id
    )
    return int(session.scalar(stmt) or 0)