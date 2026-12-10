"""LangChain chat-model provider (optional)."""

from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.services.chat.llm.base import LLMProvider

try:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI
except Exception:  # pragma: no cover - langchain optional
    ChatOpenAI = None  # type: ignore[assignment]
    HumanMessage = SystemMessage = None  # type: ignore[assignment]


class LangChainProvider(LLMProvider):
    name = "langchain"

    def __init__(self) -> None:
        self._llm = None
        if ChatOpenAI is not None and settings.openai_api_key:
            try:
                self._llm = ChatOpenAI(
                    api_key=settings.openai_api_key,
                    model=settings.langchain_model,
                    temperature=0.3,
                    timeout=settings.llm_timeout_seconds,
                )
            except Exception:  # pragma: no cover
                self._llm = None

    @property
    def available(self) -> bool:
        return self._llm is not None

    def classify_intent(self, text: str, candidate_intents: list[str]) -> tuple[str, float]:
        return "unknown", 0.0

    def extract_entities(self, text: str, intent: str) -> dict[str, Any]:
        return {}

    def generate_reply(self, messages, context, temperature=0.3) -> str:
        if not self.available:
            return ""
        try:
            lm = ChatOpenAI(
                api_key=settings.openai_api_key,
                model=settings.langchain_model,
                temperature=temperature,
                timeout=settings.llm_timeout_seconds,
            )
            prompt = [SystemMessage(content=context)]
            for m in messages:
                if m["role"] == "user":
                    prompt.append(HumanMessage(content=m["content"]))
                else:
                    from langchain_core.messages import AIMessage

                    prompt.append(AIMessage(content=m["content"]))
            result = lm.invoke(prompt)
            return result.content or ""
        except Exception:  # pragma: no cover
            return ""
