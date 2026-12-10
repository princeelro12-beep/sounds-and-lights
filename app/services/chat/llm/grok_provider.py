"""xAI Grok provider.

xAI's API is OpenAI-compatible (chat completions + tool calling at
``https://api.x.ai/v1``), so this is the OpenAI provider pointed at xAI.

Configure with ``XAI_API_KEY`` (from https://console.x.ai) and optionally
``XAI_MODEL`` (default ``grok-4.3``; ``grok-4.7`` is xAI's newest flagship).
"""

from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.services.chat.llm.openai_provider import OpenAIProvider


class GrokProvider(OpenAIProvider):
    name = "grok"

    def __init__(self, *, client: Any = None) -> None:
        super().__init__(
            api_key=settings.xai_api_key,
            model=settings.xai_model,
            base_url=settings.xai_base_url,
            client=client,
        )
