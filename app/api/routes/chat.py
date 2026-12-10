"""Chatbot routes."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Path, Request
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.errors import NotFoundError, RateLimitError
from app.models.chat import ChatSession
from app.schemas.chat import ChatMessageIn, ChatReply, ChatSessionCreate
from app.services.chat.engine import ChatEngine

router = APIRouter(prefix="/api/chat", tags=["chat"])

# --------------------------------------------------------------- rate limit
# A simple in-process sliding window per visitor IP.  It keeps a public AI
# chat from being used to run up the model bill.
_WINDOW_SECONDS = 60.0
_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def _check_rate_limit(request: Request) -> None:
    limit = settings.chat_rate_limit_per_minute
    if limit <= 0:
        return
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _lock:
        window = _hits[key]
        while window and now - window[0] > _WINDOW_SECONDS:
            window.popleft()
        if len(window) >= limit:
            raise RateLimitError("You're sending messages very quickly. Please wait a moment and try again.")
        window.append(now)
        if len(_hits) > 10_000:  # forget idle visitors
            for stale in [k for k, v in _hits.items() if not v or now - v[-1] > _WINDOW_SECONDS]:
                _hits.pop(stale, None)


@router.get("/status")
def chat_status(db: SessionDep):
    """Which engine is answering (shown in the chat header)."""
    engine = ChatEngine(db)
    return {
        "engine": engine.engine_name,
        "ai": engine.ai_enabled,
        "model": getattr(engine.llm, "model", None) if engine.ai_enabled else None,
    }


@router.post("/sessions")
def create_session(payload: ChatSessionCreate, db: SessionDep):
    session = ChatEngine(db).create_session(customer_email=payload.customer_email)
    db.commit()  # the session must exist before the first message arrives
    return {"session_key": session.session_key}


@router.get("/sessions/{session_key}/messages")
def list_messages(db: SessionDep, session_key: str = Path(..., max_length=64)):
    row = db.execute(select(ChatSession).where(ChatSession.session_key == session_key)).scalars().first()
    if row is None:
        raise NotFoundError("Chat session not found")
    return [
        {
            "id": m.id,
            "role": m.role.value,
            "content": m.content,
            "intent": m.intent,
            "actions": (m.entities or {}).get("actions", []),
            "created_at": m.created_at.isoformat(),
        }
        for m in row.messages
    ]


@router.post("/sessions/{session_key}/messages", response_model=ChatReply)
def send_message(
    payload: ChatMessageIn,
    request: Request,
    db: SessionDep,
    session_key: str = Path(..., max_length=64),
):
    _check_rate_limit(request)
    return ChatEngine(db).handle(session_key, payload.message.strip())
