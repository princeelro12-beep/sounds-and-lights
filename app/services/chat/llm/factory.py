"""LLM provider factory with graceful degradation."""

from __future__ import annotations

from app.core.config import settings
from app.services.chat.llm.base import LLMProvider
from app.services.chat.llm.langchain_provider import LangChainProvider
from app.services.chat.llm.openai_provider import OpenAIProvider
from app.services.chat.llm.rule_provider import RuleProvider

_PROVIDERS = {
    "openai": OpenAIProvider,
    "langchain": LangChainProvider,
    "rule": RuleProvider,
}


def build_provider() -> LLMProvider:
    """Pick a provider; always fall back to the rule-based baseline."""
    requested = settings.llm_provider
    if requested == "rule":
        return RuleProvider()
    if requested in ("openai", "langchain") and settings.llm_enabled:
        try:
            return _PROVIDERS[requested]()
        except Exception:
            pass
    # auto: try openai, then langchain, then rule
    for name in ("openai", "langchain"):
        if settings.llm_enabled:
            try:
                return _PROVIDERS[name]()
            except Exception:
                continue
    return RuleProvider()
