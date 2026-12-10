"""Admin messages API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep, require_admin, require_csrf
from app.core.errors import NotFoundError
from app.models.admin import AdminUser
from app.models.enums import ConversationStatus
from app.models.message import Conversation as ConversationModel
from app.schemas.message import (
    AdminMessageCreate,
    ConversationDetailOut,
    ConversationOut,
    ConversationUpdate,
)
from app.services.message_service import (
    admin_reply,
    get_admin_conversations,
    get_admin_unread_count,
    get_conversation_detail,
    mark_as_read,
    update_conversation_status,
)

router = APIRouter(prefix="/api/admin/messages", tags=["admin-messages"])


def _get(db, conversation_id: int) -> ConversationModel:
    conversation = db.get(ConversationModel, conversation_id)
    if conversation is None:
        raise NotFoundError("Conversation not found")
    return conversation


def _detail(db, conversation_id: int, admin: AdminUser) -> dict:
    detail = get_conversation_detail(db, conversation_id, admin=admin)
    if not detail:
        raise NotFoundError("Conversation not found")
    return detail


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    status: ConversationStatus | None = Query(None),
    search: str | None = Query(None, max_length=200),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    conversations = get_admin_conversations(db, admin, status, search, limit, offset)
    return [ConversationOut(**c) for c in conversations]


@router.get("/unread-count")
def get_unread_count(db: SessionDep, admin: AdminUser = Depends(require_admin)):
    return {"count": get_admin_unread_count(db, admin)}


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(conversation_id: int, db: SessionDep, admin: AdminUser = Depends(require_admin)):
    return ConversationDetailOut(**_detail(db, conversation_id, admin))


@router.post("/{conversation_id}/reply", response_model=ConversationDetailOut)
def reply_to_conversation(
    conversation_id: int,
    data: AdminMessageCreate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    _detail(db, conversation_id, admin)  # authorisation: assigned to me or unassigned
    updated = admin_reply(db, _get(db, conversation_id), admin, data)
    db.commit()
    return ConversationDetailOut(**updated)


@router.patch("/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: int,
    data: ConversationUpdate,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    _detail(db, conversation_id, admin)
    if data.status:
        update_conversation_status(db, _get(db, conversation_id), data.status)
        db.commit()
    return ConversationOut(**_detail(db, conversation_id, admin))


@router.patch("/{conversation_id}/read", response_model=ConversationOut)
def mark_conversation_read(
    conversation_id: int,
    db: SessionDep,
    admin: AdminUser = Depends(require_admin),
    _csrf: None = Depends(require_csrf),
):
    _detail(db, conversation_id, admin)
    mark_as_read(db, _get(db, conversation_id), "admin")
    db.commit()
    return ConversationOut(**_detail(db, conversation_id, admin))
