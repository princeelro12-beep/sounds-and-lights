"""Regression tests for bugs fixed during the 2026-12 refactor."""

from __future__ import annotations

from helpers import FUTURE_ISO

from app.core.config import settings


def _payload(**overrides):
    data = {
        "package_slug": "acoustic-set",
        "event_date": FUTURE_ISO,
        "start_time": "18:00",
        "end_time": "22:00",
        "customer_name": "Alice Smith",
        "customer_email": "alice@example.com",
        "guest_count": 50,
    }
    data.update(overrides)
    return data


def _admin(client):
    r = client.post(
        "/api/admin/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": r.cookies["fd_csrf"]}


def _addons(client):
    return client.get("/api/catalog/addons").json()


# ------------------------------------------------------------------ booking input
def test_negative_addon_quantity_rejected(client):
    addon = _addons(client)[0]
    r = client.post("/api/bookings", json=_payload(add_ons=[{"equipment_id": addon["id"], "quantity": -5}]))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_negative_extra_price_rejected(client):
    r = client.post(
        "/api/bookings/quote",
        json={"package_slug": "acoustic-set", "extras": [{"label": "x", "unit_price": -1000}]},
    )
    assert r.status_code == 422


def test_non_addon_equipment_cannot_be_added(client):
    regular = next(e for e in client.get("/api/catalog/equipment").json() if not e["is_addon"])
    r = client.post("/api/bookings", json=_payload(add_ons=[{"equipment_id": regular["id"], "quantity": 1}]))
    assert r.status_code == 422


def test_duplicate_addons_are_merged(client):
    addon = _addons(client)[0]
    r = client.post(
        "/api/bookings",
        json=_payload(
            add_ons=[
                {"equipment_id": addon["id"], "quantity": 1},
                {"equipment_id": addon["id"], "quantity": 1},
            ]
        ),
    )
    assert r.status_code == 201, r.text
    add_ons = r.json()["add_ons"]
    assert len(add_ons) == 1 and add_ons[0]["quantity"] == 2
    assert add_ons[0]["equipment_name"] == addon["name"]


def test_client_cannot_choose_booking_source(client):
    r = client.post("/api/bookings", json=_payload(source="admin"))
    assert r.status_code == 201
    assert r.json()["source"] == "web"


def test_invalid_promo_is_reported_not_silently_ignored(client):
    q = client.post("/api/bookings/quote", json={"package_slug": "acoustic-set", "promo_code": "NOPE"}).json()
    assert q["promo_valid"] is False and q["promo_message"]
    r = client.post("/api/bookings", json=_payload(promo_code="NOPE"))
    assert r.status_code == 422


def test_new_booking_balance_is_full_total(client):
    b = client.post("/api/bookings", json=_payload()).json()
    assert b["balance_due"] == b["total"]


# ------------------------------------------------------------------ availability
def test_setup_buffer_enforced_when_creating(client):
    """The in-transaction check must use the hold window (event + setup/teardown)."""
    big = _payload(package_slug="major-concert-setup", guest_count=1000)
    assert client.post("/api/bookings", json=big).status_code == 201
    # starts 30 minutes after the first one ends: inside its teardown buffer
    second = dict(big, start_time="22:30", end_time="23:59", customer_email="bob@example.com")
    r = client.post("/api/bookings", json=second)
    assert r.status_code == 409, r.text


def test_availability_with_alternatives_does_not_500(client):
    big = _payload(package_slug="major-concert-setup", guest_count=1000)
    client.post("/api/bookings", json=big)
    r = client.post(
        "/api/availability",
        json={
            "package_slug": "major-concert-setup",
            "event_date": FUTURE_ISO,
            "start_time": "18:00",
            "end_time": "22:00",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is False
    assert all("conflicting_bookings" not in c for c in body["conflicts"])  # no leaking other references


def test_availability_missing_fields_is_422(client):
    r = client.post("/api/availability", json={"package_slug": "acoustic-set"})
    assert r.status_code == 422


# ------------------------------------------------------------------ chat
def test_chat_session_persists_between_requests(client):
    key = client.post("/api/chat/sessions", json={}).json()["session_key"]
    r = client.post(f"/api/chat/sessions/{key}/messages", json={"message": "hello"})
    assert r.status_code == 200, r.text


def test_chat_cannot_cancel_without_matching_email(client):
    ref = client.post("/api/bookings", json=_payload()).json()["reference"]
    key = client.post("/api/chat/sessions", json={}).json()["session_key"]
    client.post(f"/api/chat/sessions/{key}/messages", json={"message": f"cancel {ref}"})
    status = client.get(f"/api/bookings/{ref}?email=alice@example.com").json()["status"]
    assert status == "pending"


# ------------------------------------------------------------------ admin
def test_admin_delete_used_equipment_deactivates(client):
    headers = _admin(client)
    pkg = client.get("/api/catalog/packages/acoustic-set").json()
    equipment_id = pkg["items"][0]["equipment_id"]
    r = client.delete(f"/api/admin/inventory/{equipment_id}", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["deactivated"] is True
    # the package still contains its component
    assert len(client.get("/api/catalog/packages/acoustic-set").json()["items"]) == len(pkg["items"])


def test_admin_delete_booked_package_hides_it(client):
    headers = _admin(client)
    client.post("/api/bookings", json=_payload())
    pkg = client.get("/api/catalog/packages/acoustic-set").json()
    r = client.delete(f"/api/admin/packages/{pkg['id']}", headers=headers)
    assert r.status_code == 200 and r.json()["deactivated"] is True
    assert client.get("/api/catalog/packages/acoustic-set").status_code == 404


def test_admin_promo_with_dates(client):
    headers = _admin(client)
    r = client.post(
        "/api/admin/promos",
        headers=headers,
        json={
            "code": "dated10",
            "discount_type": "percent",
            "value": 10,
            "valid_from": "2026-01-01",
            "valid_to": "2030-12-31",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["code"] == "DATED10" and r.json()["valid_to"] == "2030-12-31"
    assert client.get("/api/admin/promos", headers=headers).status_code == 200


def test_admin_payment_paid_clears_balance(client):
    headers = _admin(client)
    b = client.post("/api/bookings", json=_payload()).json()
    r = client.patch(f"/api/admin/bookings/{b['id']}/payment", headers=headers, json={"payment_status": "paid"})
    assert r.status_code == 200, r.text
    assert r.json()["balance_due"] == 0


def test_admin_status_change_lists_next_actions(client):
    headers = _admin(client)
    b = client.post("/api/bookings", json=_payload()).json()
    r = client.patch(f"/api/admin/bookings/{b['id']}/status", headers=headers, json={"status": "confirmed"})
    assert r.status_code == 200, r.text
    assert set(r.json()["allowed_statuses"]) == {"completed", "cancelled"}


def test_earnings_category_filter(client):
    _admin(client)
    r = client.get("/api/admin/earnings?package_category=wedding")
    assert r.status_code == 200, r.text


def test_admin_profile_requires_csrf(client):
    _admin(client)
    assert client.patch("/api/admin/profile", json={"full_name": "X"}).status_code == 403


def test_admin_password_not_reset_on_restart(client):
    from app.core.database import session_scope
    from app.seed.seed_data import seed_database

    headers = _admin(client)
    r = client.post(
        "/api/admin/profile/change-password",
        headers=headers,
        json={"current_password": settings.admin_password, "new_password": "brand-new-pass"},
    )
    assert r.status_code == 200, r.text
    with session_scope() as s:
        seed_database(s)
    r = client.post("/api/admin/auth/login", json={"username": settings.admin_username, "password": "brand-new-pass"})
    assert r.status_code == 200


# ------------------------------------------------------------------ pages
def test_html_404_page(client):
    r = client.get("/no-such-page", headers={"accept": "text/html"})
    assert r.status_code == 404
    assert "text/html" in r.headers["content-type"]


def test_navbar_reflects_signed_in_customer(client):
    client.post(
        "/api/customer/auth/register",
        json={"username": "navuser", "email": "nav@example.com", "password": "secret1234", "full_name": "Nav User"},
    )
    html = client.get("/", headers={"accept": "text/html"}).text
    assert "Nav User" in html or "navuser" in html


def test_booking_page_requires_token(client):
    created = client.post("/api/bookings", json=_payload()).json()
    ref = created["reference"]
    client.cookies.clear()
    assert "confirm the email" in client.get(f"/booking/{ref}").text
    r = client.get(f"/booking/{ref}?t={created['access_token']}")
    assert r.status_code == 200 and ref in r.text


def test_booking_lookup_form_redirects_to_manage_link(client):
    ref = client.post("/api/bookings", json=_payload()).json()["reference"]
    r = client.post("/booking/lookup", data={"reference": ref, "email": "alice@example.com"}, follow_redirects=False)
    assert r.status_code == 303 and f"/booking/{ref}?t=" in r.headers["location"]


def test_all_pages_render(client):
    for path in ("/", "/packages", "/packages/acoustic-set", "/book", "/chat", "/booking/lookup",
                 "/customer/login", "/customer/register", "/admin/login"):
        r = client.get(path)
        assert r.status_code == 200, (path, r.text[:300])
    client.post(
        "/api/customer/auth/register",
        json={"username": "pager", "email": "pager@example.com", "password": "secret1234"},
    )
    client.post("/api/bookings", json=_payload(customer_email="pager@example.com"))
    for path in ("/customer/dashboard", "/customer/bookings", "/customer/bookings?show=all", "/customer/payments",
                 "/customer/profile", "/customer/messages"):
        r = client.get(path)
        assert r.status_code == 200, (path, r.text[:300])
    _admin(client)
    for path in ("/admin/dashboard", "/admin/bookings", "/admin/schedule", "/admin/customers", "/admin/inventory",
                 "/admin/packages", "/admin/promos", "/admin/earnings", "/admin/messages", "/admin/profile",
                 "/admin/bookings/1"):
        r = client.get(path)
        assert r.status_code == 200, (path, r.text[:300])
