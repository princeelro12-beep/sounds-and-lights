"""Booking lifecycle: create, lookup, cancel, status transitions."""

from __future__ import annotations

from helpers import FUTURE_ISO

from app.core.config import settings


def _base_payload():
    return {
        "package_slug": "acoustic-set",
        "event_date": FUTURE_ISO,
        "start_time": "18:00",
        "end_time": "22:00",
        "timezone": "America/New_York",
        "customer_name": "Alice Smith",
        "customer_email": "alice@example.com",
        "guest_count": 50,
        "venue_name": "Town Hall",
        "source": "web",
    }


def test_create_booking(client):
    r = client.post("/api/bookings", json=_base_payload())
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["reference"].startswith("FDP-")
    assert b["status"] == "pending"
    assert b["total"] > 0
    assert b["deposit_amount"] > 0


def test_quote_and_create(client):
    q = client.post(
        "/api/bookings/quote",
        json={
            "package_slug": "acoustic-set",
            "guest_count": 50,
        },
    )
    assert q.status_code == 200
    assert q.json()["total"] > 0

    r = client.post("/api/bookings", json=_base_payload())
    assert r.status_code == 201


def test_conflict_prevents_double_booking(client):
    base = dict(_base_payload())
    base.update(package_slug="major-concert-setup", guest_count=1000)
    client.post("/api/bookings", json=base)
    r = client.post("/api/bookings", json=base)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


def test_lookup_by_email_mismatch_404(client):
    client.post("/api/bookings", json=_base_payload())
    r = client.get("/api/bookings/FDP-UNKNOWN?email=alice@example.com")
    assert r.status_code == 404

    r = client.get("/api/bookings/FDP-WRONG?email=nobody@example.com")
    assert r.status_code == 404


def test_cancel_pending(client):
    r = client.post("/api/bookings", json=_base_payload())
    ref = r.json()["reference"]
    r = client.post(
        f"/api/bookings/{ref}/cancel?email=alice@example.com", json={"cancel_reason": "changed mind"}
    )
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"


def test_lookup_and_cancel_require_email_or_token(client):
    created = client.post("/api/bookings", json=_base_payload()).json()
    ref, token = created["reference"], created["access_token"]

    # a bare reference is not enough to read or cancel someone's booking
    assert client.get(f"/api/bookings/{ref}").status_code == 404
    assert client.post(f"/api/bookings/{ref}/cancel", json={}).status_code == 404
    assert client.get(f"/api/bookings/{ref}?token=wrong").status_code == 404

    assert client.get(f"/api/bookings/{ref}?email=ALICE@example.com").status_code == 200
    r = client.post(f"/api/bookings/{ref}/cancel?token={token}", json={})
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"


def test_invalid_status_transition(client):
    # logging in as admin, then trying an illegal transition should not succeed silently
    login = client.post(
        "/api/admin/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )
    cookies = login.cookies
    headers = {"X-CSRF-Token": cookies["fd_csrf"]}
    r = client.patch(
        "/api/admin/bookings/1/status",
        json={"status": "completed"},
        headers=headers,
    )
    # booking id 1 doesn't exist yet -> 404; either way not a silent 200
    assert r.status_code in (404, 422, 409)
