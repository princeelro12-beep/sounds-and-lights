"""OpenAI chat-completions provider."""

from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.services.chat.llm.base import LLMProvider

try:
    from openai import APIConnectionError, APIError, OpenAI, RateLimitError
except Exception:  # pragma: no cover - openai optional
    OpenAI = None  # type: ignore[assignment]
    APIError = APIConnectionError = RateLimitError = Exception  # type: ignore[assignment]


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self) -> None:
        self._client = None
        if OpenAI is not None and settings.openai_api_key:
            kwargs = {"api_key": settings.openai_api_key}
            if settings.openai_base_url:
                kwargs["base_url"] = settings.openai_base_url
            try:
                self._client = OpenAI(**kwargs)
            except Exception:  # pragma: no cover
                self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    def classify_intent(self, text: str, candidate_intents: list[str]) -> tuple[str, float]:
        if not self.available:
            return "unknown", 0.0
        system = (
            "You classify a customer's message into ONE intent. "
            f"Valid intents: {', '.join(candidate_intents)}. "
            'Reply with JSON only: {"intent": "...", "confidence": 0.0-1.0}.'
        )
        try:
            completion = self._client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": text},
                ],
                temperature=0,
                max_tokens=60,
            )
            content = completion.choices[0].message.content or "{}"
            import json as _json

            data = _json.loads(content)
            intent = str(data.get("intent", "unknown"))
            confidence = float(data.get("confidence", 0.0))
            if intent not in candidate_intents:
                intent = "unknown"
                confidence = 0.0
            return intent, max(0.0, min(1.0, confidence))
        except (
            APIError,
            APIConnectionError,
            RateLimitError,
            Exception,
        ):  # pragma: no cover
            return "unknown", 0.0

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
            completion = self._client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": text},
                ],
                temperature=0,
                max_tokens=150,
            )
            content = completion.choices[0].message.content or "{}"
            import json as _json

            return _json.loads(content)
        except (
            APIError,
            APIConnectionError,
            RateLimitError,
            Exception,
        ):  # pragma: no cover
            return {}

    def generate_reply(self, messages, context, temperature=0.3) -> str:
        if not self.available:
            return ""
        try:
            completion = self._client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {"role": "system", "content": context},
                    *messages,
                ],
                temperature=temperature,
                max_tokens=400,
            )
            return completion.choices[0].message.content or ""
        except (
            APIError,
            APIConnectionError,
            RateLimitError,
            Exception,
        ):  # pragma: no cover
            return ""
