"""Grok-powered assistant: provider selection, tool calling, fallback and guard rails.

A fake OpenAI-compatible client stands in for xAI, so no network or API key is needed.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from helpers import FUTURE_ISO

from app.core.config import settings


class FakeClient:
    """Replays scripted assistant messages and records every request."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return SimpleNamespace(choices=[SimpleNamespace(message=step)])


def tool_call(call_id, name, args):
    return SimpleNamespace(id=call_id, type="function", function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def assistant(content=None, calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or None)


def _use_fake_grok(monkeypatch, fake):
    from app.services.chat import engine as engine_module
    from app.services.chat.llm.grok_provider import GrokProvider

    monkeypatch.setattr(engine_module, "build_provider", lambda: GrokProvider(client=fake))


def _chat(client, text):
    key = client.post("/api/chat/sessions", json={}).json()["session_key"]
    return client.post(f"/api/chat/sessions/{key}/messages", json={"message": text})


def test_factory_picks_grok_when_configured(client, monkeypatch):
    from app.services.chat.llm import factory
    from app.services.chat.llm.grok_provider import GrokProvider

    monkeypatch.setattr(settings, "llm_provider", "grok")
    monkeypatch.setattr(settings, "xai_api_key", "xai-test-key")
    factory._cache.clear()
    provider = factory.build_provider()
    assert isinstance(provider, GrokProvider)
    assert provider.model == settings.xai_model
    assert str(provider._client.base_url).rstrip("/") == "https://api.x.ai/v1"
    factory._cache.clear()


def test_grok_without_key_falls_back_to_rules(client, monkeypatch):
    from app.services.chat.llm import factory
    from app.services.chat.llm.rule_provider import RuleProvider

    monkeypatch.setattr(settings, "llm_provider", "grok")
    monkeypatch.setattr(settings, "xai_api_key", "")
    assert isinstance(factory.build_provider(), RuleProvider)


def test_grok_checks_availability_and_returns_booking_link(client, monkeypatch):
    fake = FakeClient([
        assistant(calls=[tool_call("c1", "check_availability",
                                   {"package_slug": "acoustic-set", "date": FUTURE_ISO,
                                    "start_time": "18:00", "end_time": "22:00"})]),
        assistant(calls=[tool_call("c2", "create_booking_link",
                                   {"package_slug": "acoustic-set", "date": FUTURE_ISO,
                                    "start_time": "18:00", "end_time": "22:00", "guest_count": 40})]),
        assistant(content="Good news — the **Acoustic Set** is free! Tap the button to finish booking."),
    ])
    _use_fake_grok(monkeypatch, fake)

    r = _chat(client, f"Is the acoustic set free on {FUTURE_ISO} 6-10pm for 40 people?")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["engine"] == "grok"
    assert "Acoustic Set" in body["reply"]
    urls = [a["url"] for a in body["actions"]]
    assert any(u.startswith("/book?package=acoustic-set") and "guests=40" in u for u in urls)

    first = fake.requests[0]
    assert first["model"] == settings.xai_model
    assert {t["function"]["name"] for t in first["tools"]} >= {"check_availability", "get_quote", "create_booking_link"}
    system = first["messages"][0]["content"]
    assert "acoustic-set" in system and settings.currency_code in system
    tool_result = next(m for m in fake.requests[1]["messages"] if m["role"] == "tool")
    assert json.loads(tool_result["content"])["available"] is True

    # the conversation (with action buttons) is stored for when the visitor returns
    key = client.post("/api/chat/sessions", json={}).json()["session_key"]
    assert client.get(f"/api/chat/sessions/{key}/messages").status_code == 200


def test_grok_quote_uses_server_prices(client, monkeypatch):
    fake = FakeClient([
        assistant(calls=[tool_call("q1", "get_quote", {"package_slug": "acoustic-set", "guest_count": 30})]),
        assistant(content="The Acoustic Set comes to the total shown."),
    ])
    _use_fake_grok(monkeypatch, fake)
    assert _chat(client, "How much is the acoustic set for 30 guests?").status_code == 200
    quote = json.loads(next(m for m in fake.requests[1]["messages"] if m["role"] == "tool")["content"])
    expected = client.post("/api/bookings/quote", json={"package_slug": "acoustic-set", "guest_count": 30}).json()
    assert quote["total"] == settings.format_money(expected["total"])


def test_grok_error_falls_back_to_rule_engine(client, monkeypatch):
    _use_fake_grok(monkeypatch, FakeClient([RuntimeError("xAI is down")]))
    r = _chat(client, "hello")
    assert r.status_code == 200, r.text
    assert r.json()["engine"] == "rules"
    assert r.json()["reply"]


def test_lookup_tool_requires_matching_email(client):
    from app.core.database import session_scope
    from app.services.chat.assistant import BookingAssistant

    booking = client.post(
        "/api/bookings",
        json={"package_slug": "acoustic-set", "event_date": FUTURE_ISO, "start_time": "18:00", "end_time": "22:00",
              "customer_name": "Alice Smith", "customer_email": "alice@example.com", "guest_count": 40},
    ).json()
    with session_scope() as db:
        bot = BookingAssistant(db, llm=None)
        actions: list = []
        denied = bot.run_tool("lookup_booking", json.dumps({"reference": booking["reference"], "email": "eve@x.com"}), actions)
        assert "error" in denied and not actions
        ok = bot.run_tool("lookup_booking", json.dumps({"reference": booking["reference"], "email": "alice@example.com"}), actions)
        assert ok["status"] == "pending" and actions[0]["url"].startswith(f"/booking/{booking['reference']}?t=")


def test_chat_rate_limit(client, monkeypatch):
    from app.api.routes import chat as chat_routes

    monkeypatch.setattr(settings, "chat_rate_limit_per_minute", 2)
    chat_routes._hits.clear()
    key = client.post("/api/chat/sessions", json={}).json()["session_key"]
    codes = [client.post(f"/api/chat/sessions/{key}/messages", json={"message": "hi"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    chat_routes._hits.clear()


def test_chat_status_reports_engine(client):
    assert client.get("/api/chat/status").json() == {"engine": "rules", "ai": False, "model": None}
