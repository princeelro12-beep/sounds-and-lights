"""LLM provider abstraction.

The chatbot is *rule-first*: the rule engine is authoritative for anything
transactional.  LLM providers are used only to (a) classify free-form input
when the rule router is unsure, and (b) phrase answers.  An LLM never writes
to the database on its own authority -- every tool it may request is executed
by deterministic service code.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LLMReply:
    content: str = ""
    intent: str | None = None
    confidence: float = 0.0
    entities: dict[str, Any] = field(default_factory=dict)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


class LLMProvider(ABC):
    """Interface every chatbot LLM backend must satisfy."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def classify_intent(self, text: str, candidate_intents: list[str]) -> tuple[str, float]:
        """Return (intent, confidence) for the user's message."""

    @abstractmethod
    def extract_entities(self, text: str, intent: str) -> dict[str, Any]:
        """Return structured entities (date, time, guests, package, ...)."""

    @abstractmethod
    def generate_reply(
        self,
        messages: list[dict[str, str]],
        context: str,
        temperature: float = 0.3,
    ) -> str:
        """Generate a conversational reply given prior turns + knowledge context."""
