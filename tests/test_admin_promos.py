"""Admin promo-code CRUD."""

from __future__ import annotations

from app.core.config import settings


def _admin_login(client):
    r = client.post(
        "/api/admin/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    return client.cookies


def test_admin_list_promos(client):
    _admin_login(client)
    r = client.get("/api/admin/promos")
    assert r.status_code == 200, r.text
    data = r.json()
    codes = {p["code"] for p in data}
    assert {"WELCOME10", "WED150", "FESTIVAL20"}.issubset(codes)


def test_admin_create_promo(client):
    cookies = _admin_login(client)
    csrf = cookies.get("fd_csrf")
    r = client.post(
        "/api/admin/promos",
        json={
            "code": "TEST20",
            "description": "20% off test",
            "discount_type": "percent",
            "value": 20.0,
            "min_subtotal": 100.0,
            "max_uses": 10,
            "is_active": True,
        },
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    assert r.status_code == 201, r.text
    assert r.json()["code"] == "TEST20"
    assert r.json()["uses_count"] == 0


def test_admin_create_duplicate_promo(client):
    cookies = _admin_login(client)
    csrf = cookies.get("fd_csrf")
    client.post(
        "/api/admin/promos",
        json={"code": "DUP99", "discount_type": "fixed", "value": 5.0, "is_active": True},
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    r = client.post(
        "/api/admin/promos",
        json={"code": "DUP99", "discount_type": "fixed", "value": 5.0, "is_active": True},
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    assert r.status_code == 409, r.text


def test_admin_update_promo(client):
    cookies = _admin_login(client)
    csrf = cookies.get("fd_csrf")
    client.post(
        "/api/admin/promos",
        json={"code": "UPD99", "discount_type": "fixed", "value": 5.0, "is_active": True},
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    r = client.get("/api/admin/promos?q=UPD99")
    pid = r.json()[0]["id"]
    r = client.patch(
        f"/api/admin/promos/{pid}",
        json={"value": 12.0, "is_active": False},
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    assert r.json()["value"] == 12.0
    assert r.json()["is_active"] is False


def test_admin_delete_promo(client):
    cookies = _admin_login(client)
    csrf = cookies.get("fd_csrf")
    client.post(
        "/api/admin/promos",
        json={"code": "DEL99", "discount_type": "fixed", "value": 1.0, "is_active": True},
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    r = client.get("/api/admin/promos?q=DEL99")
    pid = r.json()[0]["id"]
    r = client.delete(
        f"/api/admin/promos/{pid}",
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    assert r.status_code == 204, r.text
    r = client.get("/api/admin/promos?q=DEL99")
    assert r.json() == []


def test_admin_promo_requires_csrf(client):
    _admin_login(client)
    r = client.post(
        "/api/admin/promos",
        json={"code": "NOCSRF", "discount_type": "fixed", "value": 1.0, "is_active": True},
    )
    assert r.status_code == 403, r.text
