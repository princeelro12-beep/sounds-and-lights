"""Chatbot LLM fallback: rules work without an API key / when the LLM fails."""

from __future__ import annotations

from app.services.chat.llm.factory import build_provider
from app.services.chat.llm.rule_provider import RuleProvider


def test_factory_falls_back_to_rule_without_key(client):
    from app.core import config

    config.settings.llm_provider = "openai"
    config.settings.openai_api_key = ""
    provider = build_provider()
    assert isinstance(provider, RuleProvider)
    assert provider.available is True


def test_rule_provider_classify_and_extract(client):
    from app.services.chat.router import classify
    from app.services.chat.entities import extract_entities

    intent, conf = classify("I want to book the wedding package")
    assert intent in ("start_booking", "check_availability", "faq.package_detail")
    entities = extract_entities("alice@example.com on 2026-12-20 for 100 guests", "start_booking")
    assert entities.get("email") == "alice@example.com"
    assert entities.get("date") == "2026-12-20"
    assert entities.get("guests") == 100
