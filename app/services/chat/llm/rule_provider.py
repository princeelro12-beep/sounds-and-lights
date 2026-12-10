"""Rule-based LLM provider: the always-available baseline."""

from __future__ import annotations

from typing import Any

from app.services.chat.entities import extract_entities as rule_extract
from app.services.chat.router import classify as rule_classify

from ..knowledge import answer
from .base import LLMProvider


class RuleProvider(LLMProvider):
    name = "rule"

    @property
    def available(self) -> bool:
        return True

    def classify_intent(self, text: str, candidate_intents: list[str]) -> tuple[str, float]:
        intent, confidence = rule_classify(text)
        if intent not in candidate_intents:
            intent = "unknown"
            confidence = 0.0
        return intent, confidence

    def extract_entities(self, text: str, intent: str) -> dict[str, Any]:
        return rule_extract(text, intent)

    def generate_reply(self, messages, context, temperature=0.3) -> str:
        user_text = messages[-1]["content"] if messages else ""
        reply = answer(user_text)
        if reply:
            return reply
        return (
            "I'm here to help with sound and lighting rentals. You can ask me about "
            "pricing, packages, availability, or start a booking. What would you like to do?"
        )
