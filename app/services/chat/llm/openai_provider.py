"""OpenAI-compatible chat-completions provider.

Used for OpenAI itself and for any API that speaks the same protocol — notably
xAI's Grok (see :mod:`grok_provider`).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.core.config import settings
from app.services.chat.llm.base import LLMProvider

logger = logging.getLogger(__name__)

try:
    from openai import OpenAI
except Exception:  # pragma: no cover - openai optional
    OpenAI = None  # type: ignore[assignment]


class OpenAIProvider(LLMProvider):
    name = "openai"
    #: this provider can run the tool-calling assistant (see app.services.chat.assistant)
    supports_tools = True

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        client: Any = None,
    ) -> None:
        self.model = model or settings.openai_model
        self._client = client
        key = settings.openai_api_key if api_key is None else api_key
        url = settings.openai_base_url if base_url is None else base_url
        if self._client is None and OpenAI is not None and key:
            kwargs: dict[str, Any] = {"api_key": key, "timeout": settings.llm_timeout_seconds, "max_retries": 1}
            if url:
                kwargs["base_url"] = url
            try:
                self._client = OpenAI(**kwargs)
            except Exception:  # pragma: no cover
                logger.exception("could not create %s client", self.name)
                self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    # ------------------------------------------------------------ primitives
    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.3,
        max_tokens: int = 700,
    ):
        """One chat-completions call; returns the assistant message object.

        Raises on transport/API errors so callers can fall back deliberately.
        """
        if not self.available:
            raise RuntimeError(f"{self.name} provider is not configured")
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        completion = self._client.chat.completions.create(**kwargs)
        return completion.choices[0].message

    def _json_call(self, system: str, text: str, max_tokens: int) -> dict[str, Any]:
        message = self.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": text}],
            temperature=0,
            max_tokens=max_tokens,
        )
        content = (message.content or "{}").strip()
        if content.startswith("```"):
            content = content.strip("`").removeprefix("json").strip()
        data = json.loads(content)
        return data if isinstance(data, dict) else {}

    # ------------------------------------------------------------ interface
    def classify_intent(self, text: str, candidate_intents: list[str]) -> tuple[str, float]:
        if not self.available:
            return "unknown", 0.0
        system = (
            "You classify a customer's message into ONE intent. "
            f"Valid intents: {', '.join(candidate_intents)}. "
            'Reply with JSON only: {"intent": "...", "confidence": 0.0-1.0}.'
        )
        try:
            data = self._json_call(system, text, 60)
            intent = str(data.get("intent", "unknown"))
            confidence = float(data.get("confidence", 0.0))
        except Exception:
            logger.warning("%s intent classification failed", self.name, exc_info=True)
            return "unknown", 0.0
        if intent not in candidate_intents:
            return "unknown", 0.0
        return intent, max(0.0, min(1.0, confidence))

    def extract_entities(self, text: str, intent: str) -> dict[str, Any]:
        if not self.available:
            return {}
        system = (
            "Extract booking entities from the user's message as JSON. "
            "Fields: package (name/slug), date (YYYY-MM-DD), start_time (HH:MM), "
            "end_time (HH:MM), guests (int), name, email, phone, venue, notes. "
            "Omit unknown fields. Reply with JSON only."
        )
        try:
            return self._json_call(system, text, 150)
        except Exception:
            logger.warning("%s entity extraction failed", self.name, exc_info=True)
            return {}

    def generate_reply(self, messages, context, temperature=0.3) -> str:
        if not self.available:
            return ""
        try:
            message = self.chat([{"role": "system", "content": context}, *messages], temperature=temperature)
            return message.content or ""
        except Exception:
            logger.warning("%s reply generation failed", self.name, exc_info=True)
            return ""
