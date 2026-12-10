"""LLM provider factory with graceful degradation."""

from __future__ import annotations

import logging

from app.core.config import settings
from app.services.chat.llm.base import LLMProvider
from app.services.chat.llm.grok_provider import GrokProvider
from app.services.chat.llm.langchain_provider import LangChainProvider
from app.services.chat.llm.openai_provider import OpenAIProvider
from app.services.chat.llm.rule_provider import RuleProvider

logger = logging.getLogger(__name__)

_PROVIDERS = {
    "grok": GrokProvider,
    "openai": OpenAIProvider,
    "langchain": LangChainProvider,
}


def _try(name: str) -> LLMProvider | None:
    try:
        provider = _PROVIDERS[name]()
    except Exception:
        logger.exception("could not start %s provider", name)
        return None
    return provider if provider.available else None


_cache: dict[tuple, LLMProvider] = {}


def build_provider() -> LLMProvider:
    """Pick a provider; always fall back to the rule-based baseline.

    ``LLM_PROVIDER=grok`` uses xAI when ``XAI_API_KEY`` is set; ``auto`` tries
    Grok, then OpenAI, then LangChain, and finally the rule engine.  Providers
    are cached per configuration so HTTP connections are reused across requests.
    """
    requested = settings.llm_provider
    if requested == "rule" or not settings.llm_enabled:
        return RuleProvider()
    key = (
        requested,
        settings.xai_api_key, settings.xai_model, settings.xai_base_url,
        settings.openai_api_key, settings.openai_model, settings.openai_base_url,
    )
    if key in _cache:
        return _cache[key]
    order = [requested] if requested in _PROVIDERS else ["grok", "openai", "langchain"]
    for name in order:
        provider = _try(name)
        if provider is not None:
            _cache.clear()
            _cache[key] = provider
            return provider
    return RuleProvider()
