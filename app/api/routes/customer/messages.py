"""Customer messages API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep, require_customer
from app.core.errors import NotFoundError
from app.models.customer import CustomerUser
from app.models.enums import ConversationStatus
from app.models.message import Conversation
from app.schemas.message import ConversationCreate, ConversationDetailOut, ConversationOut, MessageCreate
from app.services.message_service import (
    create_conversation,
    customer_reply,
    get_conversation_detail,
    get_customer_conversations,
    get_customer_unread_count,
    mark_as_read,
)

router = APIRouter(prefix="/api/customer/messages", tags=["customer-messages"])


def _own_conversation(db, conversation_id: int, customer: CustomerUser) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.customer_user_id != customer.id:
        raise NotFoundError("Conversation not found")
    return conversation


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
    status: ConversationStatus | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    return [ConversationOut(**c) for c in get_customer_conversations(db, customer, status, limit, offset)]


@router.get("/unread-count")
def unread_count(db: SessionDep, customer: CustomerUser = Depends(require_customer)):
    return {"count": get_customer_unread_count(db, customer)}


@router.post("", response_model=ConversationDetailOut, status_code=201)
def create_conversation_route(
    data: ConversationCreate,
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
):
    conversation = create_conversation(db, customer, data)
    db.commit()
    return ConversationDetailOut(**conversation)


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: int,
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
):
    conversation = get_conversation_detail(db, conversation_id, customer=customer)
    if not conversation:
        raise NotFoundError("Conversation not found")
    return ConversationDetailOut(**conversation)


@router.post("/{conversation_id}/reply", response_model=ConversationDetailOut)
def reply_to_conversation(
    conversation_id: int,
    data: MessageCreate,
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
):
    conversation = _own_conversation(db, conversation_id, customer)
    updated = customer_reply(db, conversation, customer, data)
    db.commit()
    return ConversationDetailOut(**updated)


@router.patch("/{conversation_id}/read", response_model=ConversationOut)
def mark_conversation_read(
    conversation_id: int,
    db: SessionDep,
    customer: CustomerUser = Depends(require_customer),
):
    conversation = _own_conversation(db, conversation_id, customer)
    mark_as_read(db, conversation, "customer")
    db.commit()
    return ConversationOut(**get_conversation_detail(db, conversation_id, customer=customer))
