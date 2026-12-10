"""Chatbot engine: orchestrates routing, dialogue, and replies.

When an AI model with tool calling is configured (Grok via ``XAI_API_KEY``, or
OpenAI) the conversation is handled by :class:`BookingAssistant`.  If the model
is unavailable or fails, the deterministic rule engine answers instead, so the
chat never goes silent.
"""

from __future__ import annotations

import logging

from sqlalchemy import select

from app.core.config import settings
from app.core.errors import NotFoundError
from app.models.chat import ChatMessage, ChatRole, ChatSession
from app.schemas.chat import ChatReply, Suggestion
from app.services.catalog_service import list_packages
from app.services.chat.assistant import HISTORY_TURNS, BookingAssistant
from app.services.chat.dialog import apply_entities, fresh_state, next_missing_slot
from app.services.chat.entities import extract_entities as rule_extract
from app.services.chat.handlers import HANDLERS
from app.services.chat.llm.factory import build_provider
from app.services.chat.router import classify as rule_classify

logger = logging.getLogger(__name__)

_CONFIDENCE_THRESHOLD = 0.5


class ChatEngine:
    def __init__(self, db):
        self.db = db
        self.llm = build_provider()
        self.ai_enabled = bool(getattr(self.llm, "supports_tools", False) and self.llm.available)

    @property
    def engine_name(self) -> str:
        return self.llm.name if self.ai_enabled else "rules"

    # ------------------------------------------------------------ AI path
    def _history(self, session: ChatSession) -> list[dict[str, str]]:
        rows = (
            self.db.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == session.id, ChatMessage.role.in_([ChatRole.USER, ChatRole.BOT]))
                .order_by(ChatMessage.id.desc())
                .limit(HISTORY_TURNS)
            )
            .scalars()
            .all()
        )
        return [
            {"role": "user" if m.role == ChatRole.USER else "assistant", "content": m.content[:2000]}
            for m in reversed(rows)
        ]

    def _handle_with_ai(self, session: ChatSession, message: str) -> ChatReply:
        self._append(session, ChatRole.USER.value, message)
        result = BookingAssistant(self.db, self.llm).respond(self._history(session))
        self._append(
            session,
            ChatRole.BOT.value,
            result.text,
            intent="assistant",
            entities={"actions": result.actions, "tools": result.tools_used, "engine": self.llm.name},
        )
        self.db.commit()
        return ChatReply(
            reply=result.text,
            intent="assistant",
            suggestions=[],
            session_id=session.session_key,
            actions=result.actions,
            engine=self.llm.name,
        )

    # --------------------------------------------------------------- session
    def create_session(self, customer_email: str | None = None) -> ChatSession:
        import secrets

        session_key = secrets.token_urlsafe(24)
        row = ChatSession(session_key=session_key, customer_email=customer_email, state=fresh_state())
        self.db.add(row)
        self.db.flush()
        self.db.refresh(row)
        return row

    def _get_session(self, session_key: str) -> ChatSession:
        row = self.db.query(ChatSession).filter(ChatSession.session_key == session_key).first()
        if row is None:
            raise NotFoundError("Chat session not found")
        return row

    def _append(
        self,
        session: ChatSession,
        role: str,
        content: str,
        intent: str | None = None,
        entities: dict | None = None,
    ):
        message = ChatMessage(
            session_id=session.id,
            role=role,
            content=content,
            intent=intent,
            entities=entities or {},
        )
        self.db.add(message)
        self.db.flush()
        return message

    # --------------------------------------------------------------- main
    def handle(self, session_key: str, message: str) -> ChatReply:
        session = self._get_session(session_key)
        if self.ai_enabled:
            try:
                return self._handle_with_ai(session, message)
            except Exception:
                logger.exception("%s assistant failed; answering with the rule engine", self.llm.name)
                self.db.rollback()
                session = self._get_session(session_key)
        return self._handle_with_rules(session, message)

    def _handle_with_rules(self, session: ChatSession, message: str) -> ChatReply:
        # a tool-capable model already failed this turn — don't wait on it again
        llm_assist = self.llm.available and not self.ai_enabled
        packages = [
            {
                "name": p.name,
                "slug": p.slug,
                "category": p.category.value if hasattr(p.category, "value") else p.category,
                "price_display": settings.format_money(p.base_price),
                "base_price": float(p.base_price),
                "min_guests": p.min_guests,
                "max_guests": p.max_guests,
                "items": [
                    {
                        "equipment_name": (item.equipment.name if item.equipment else ""),
                        "quantity": item.quantity,
                    }
                    for item in (p.items or [])
                ],
            }
            for p in list_packages(self.db, active_only=True)
        ]

        # 1. record the user turn
        self._append(session, ChatRole.USER.value, message)

        # 2. classify intent (rule first, LLM assist when unsure)
        intent, confidence = rule_classify(message)
        # Booking-action keywords should outrank a mere package-name mention.
        booking_words = any(w in message.lower() for w in ("book", "reserve", "rent", "hire", "i want to", "booking"))
        if booking_words and intent in (
            "faq.package_detail",
            "faq.packages",
            "faq.pricing",
        ):
            intent, confidence = "start_booking", 0.85
        if confidence < _CONFIDENCE_THRESHOLD and llm_assist:
            llm_intent, llm_conf = self.llm.classify_intent(message, list(HANDLERS.keys()) + ["unknown"])
            if llm_conf > confidence:
                intent, confidence = llm_intent, llm_conf

        # 3. extract entities
        entities = rule_extract(message, intent)
        if not entities and llm_assist:
            entities = self.llm.extract_entities(message, intent) or {}

        # 3b. resolve package from catalog name mentions in the message
        if not entities.get("package_slug"):
            lowered = message.lower()
            for p in packages:
                if p["name"].lower() in lowered:
                    entities["package"] = p["name"]
                    entities["package_slug"] = p["slug"]
                    break

        # 4. resolve package slug from entity text if needed
        if entities.get("package") and not entities.get("package_slug"):
            from app.services.catalog_service import get_package

            pkg = get_package(self.db, entities["package"]) or get_package(
                self.db, entities["package"].lower().replace(" ", "-")
            )
            if pkg:
                entities["package_slug"] = pkg.slug
                entities["package"] = pkg.name

        # 5. dialogue state
        state = dict(session.state or {})
        if not state:
            state = fresh_state()
        state = apply_entities(state, entities)
        # remember the package for the rest of the conversation
        if entities.get("package_slug"):
            state["slots"]["package"] = entities.get("package") or entities["package_slug"]
            state["slots"]["package_slug"] = entities["package_slug"]

        # 6. route to handler
        intent_for_handler = intent
        if intent == "booking.confirm" and next_missing_slot(state) is not None:
            intent_for_handler = "start_booking"
        handler = HANDLERS.get(intent_for_handler, HANDLERS["faq.pricing"])
        reply, suggestions, booking = handler(self.db, state, message, entities, packages)

        # 7. persist state + bot turn
        session.state = state
        self._append(session, ChatRole.BOT.value, reply, intent=intent, entities=entities)
        self.db.commit()

        return ChatReply(
            reply=reply,
            intent=intent,
            entities=entities,
            suggestions=[
                Suggestion(**s) if isinstance(s, dict) else Suggestion(label=s[0], value=s[1]) for s in suggestions
            ],
            session_id=session.session_key,
            booking=booking,
            engine="rules",
        )
