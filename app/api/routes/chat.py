"""Chatbot routes."""

from __future__ import annotations

from fastapi import APIRouter, Path, Request

from app.api.deps import SessionDep
from app.core.errors import NotFoundError
from app.schemas.chat import ChatMessageIn, ChatReply, ChatSessionCreate
from app.services.chat.engine import ChatEngine

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/sessions")
def create_session(payload: ChatSessionCreate, db: SessionDep):
    engine = ChatEngine(db)
    session = engine.create_session(customer_email=payload.customer_email)
    return {"session_key": session.session_key}


@router.get("/sessions/{session_key}/messages")
def list_messages(session_key: str = Path(...), db: SessionDep = None):  # type: ignore[assignment]
    from sqlalchemy import select

    from app.models.chat import ChatSession

    row = db.execute(select(ChatSession).where(ChatSession.session_key == session_key)).scalars().first()
    if row is None:
        from app.core.errors import NotFoundError

        raise NotFoundError("Session not found")
    return [
        {
            "id": m.id,
            "role": m.role.value,
            "content": m.content,
            "intent": m.intent,
            "entities": m.entities,
            "created_at": m.created_at.isoformat(),
        }
        for m in row.messages
    ]


@router.post("/sessions/{session_key}/messages", response_model=ChatReply)
def send_message(
    request: Request,
    session_key: str = Path(...),
    payload: ChatMessageIn | None = None,
    db: SessionDep = None,  # type: ignore[assignment]
):
    if payload is None or not payload.message:
        from app.core.errors import ValidationError

        raise ValidationError("message is required")
    engine = ChatEngine(db)
    reply = engine.handle(session_key, payload.message)
    return reply
