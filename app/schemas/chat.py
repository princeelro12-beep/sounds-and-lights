"""Chatbot request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Suggestion(BaseModel):
    label: str
    value: str


class ChatSessionCreate(BaseModel):
    customer_email: str | None = None


class ChatMessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)


class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    intent: str | None = None
    entities: dict[str, Any] = {}
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChatReply(BaseModel):
    reply: str
    intent: str | None = None
    entities: dict[str, Any] = {}
    suggestions: list[Suggestion] = []
    session_id: str
    booking: dict[str, Any] | None = None
    #: buttons shown under the reply, e.g. {"type": "link", "label": "Continue booking", "url": "/book?..."}
    actions: list[dict[str, str]] = []
    #: which engine answered: "grok", "openai" or "rules"
    engine: str | None = None
