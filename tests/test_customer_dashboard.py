"""Customer dashboard: to-do list, onboarding state and calendar export."""

from __future__ import annotations

from fastapi.testclient import TestClient
from helpers import FUTURE_ISO

import app.main
from app.core.config import settings


def _register(client, username="dana", email="dana@example.com"):
    r = client.post(
        "/api/customer/auth/register",
        json={"username": username, "email": email, "password": "secret1234", "full_name": "Dana Reyes"},
    )
    assert r.status_code == 201, r.text


def _book(client, **overrides):
    payload = {
        "package_slug": "acoustic-set",
        "event_date": FUTURE_ISO,
        "start_time": "18:00",
        "end_time": "22:00",
        "customer_name": "Dana Reyes",
        "customer_email": "dana@example.com",
        "guest_count": 40,
        "venue_address": "1 Test St",
    }
    payload.update(overrides)
    r = client.post("/api/bookings", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def _admin_client() -> TestClient:
    admin = TestClient(app.main.app)
    r = admin.post(
        "/api/admin/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    admin.headers["X-CSRF-Token"] = r.cookies["fd_csrf"]
    return admin


def test_new_customer_sees_onboarding(client):
    _register(client)
    html = client.get("/customer/dashboard").text
    assert "three steps" in html
    assert "Ideas for your next event" in html


def test_pending_booking_shows_review_status(client):
    _register(client)
    _book(client)
    html = client.get("/customer/dashboard").text
    assert "Your next event" in html
    assert "reviewing your Acoustic Set request" in html


def test_confirmed_unpaid_booking_asks_for_deposit(client):
    _register(client)
    booking = _book(client)
    admin = _admin_client()
    r = admin.patch(f"/api/admin/bookings/{booking['id']}/status", json={"status": "confirmed"})
    assert r.status_code == 200, r.text
    html = client.get("/customer/dashboard").text
    assert "deposit" in html and "How to pay" in html
    assert "1 thing to take care of" in html


def test_unread_message_appears_in_todo(client):
    _register(client)
    r = client.post("/api/customer/messages", json={"subject": "Hello there", "content": "Question"})
    assert r.status_code == 201, r.text
    admin = _admin_client()
    r = admin.post(f"/api/admin/messages/{r.json()['id']}/reply", json={"content": "Hi Dana!"})
    assert r.status_code == 200, r.text
    html = client.get("/customer/dashboard").text
    assert "1 new message from our team" in html


def test_calendar_file_requires_access(client):
    _register(client)
    booking = _book(client)
    ref = booking["reference"]
    r = client.get(f"/booking/{ref}/calendar.ics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    assert "BEGIN:VCALENDAR" in r.text and f"UID:{ref}@" in r.text

    stranger = TestClient(app.main.app)
    assert stranger.get(f"/booking/{ref}/calendar.ics").status_code == 404
    assert stranger.get(f"/booking/{ref}/calendar.ics?t={booking['access_token']}").status_code == 200
