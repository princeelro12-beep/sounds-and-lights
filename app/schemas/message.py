"""Message schemas for customer-admin messaging."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from app.models.enums import ConversationStatus, MessageSenderType
from pydantic import BaseModel, ConfigDict, Field

MAX_MESSAGE_LENGTH = 5000


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    sender_type: MessageSenderType
    sender_id: int
    sender_name: str
    content: str
    is_read: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationOut(BaseModel):
    id: int
    subject: str
    status: ConversationStatus
    booking_id: Optional[int] = None
    booking_reference: Optional[str] = None
    last_message_preview: Optional[str] = None
    last_message_at: datetime
    unread_count: int
    customer_name: Optional[str] = None
    admin_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut] = []


class ConversationCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    booking_id: Optional[int] = None


class ConversationUpdate(BaseModel):
    status: Optional[ConversationStatus] = None


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)


class AdminMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)