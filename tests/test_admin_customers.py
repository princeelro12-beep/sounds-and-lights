"""Admin dashboard customer management."""

from __future__ import annotations

from app.core.config import settings
from app.core.database import session_scope
from app.models.customer import CustomerUser
from sqlalchemy import select


def _admin_login(client):
    r = client.post(
        "/api/admin/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    return client.cookies


def _customer_csrf(client):
    # register a customer to obtain the customer csrf cookie
    client.post(
        "/api/customer/auth/register",
        json={"username": "cust1", "email": "cust1@example.com", "password": "secret1234"},
    )
    return client.cookies.get("fd_customer_csrf")


def test_admin_list_customers(client):
    _admin_login(client)
    r = client.get("/api/admin/customers")
    assert r.status_code == 200, r.text
    assert r.json() == []


def test_admin_customer_crud(client):
    cookies = _admin_login(client)
    # create a customer via the public register endpoint (cookies jar persists both sessions)
    client.post(
        "/api/customer/auth/register",
        json={"username": "cust1", "email": "cust1@example.com", "password": "secret1234", "full_name": "Cust One"},
    )

    r = client.get("/api/admin/customers")
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data) == 1
    assert data[0]["username"] == "cust1"
    assert data[0]["email"] == "cust1@example.com"
    assert data[0]["is_active"] is True
    assert data[0]["is_verified"] is False

    cid = data[0]["id"]

    # detail
    r = client.get(f"/api/admin/customers/{cid}")
    assert r.status_code == 200, r.text
    assert r.json()["booking_count"] == 0

    # toggle active (csrf required)
    csrf = cookies.get("fd_csrf")
    r = client.patch(
        f"/api/admin/customers/{cid}",
        json={"is_active": False},
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    assert r.json()["is_active"] is False

    # toggle verified
    r = client.patch(
        f"/api/admin/customers/{cid}",
        json={"is_verified": True},
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    assert r.json()["is_verified"] is True

    # missing csrf -> 403
    r = client.patch(
        f"/api/admin/customers/{cid}",
        json={"is_active": True},
        cookies=cookies,
    )
    assert r.status_code == 403, r.text


def test_admin_customer_not_found(client):
    _admin_login(client)
    r = client.get("/api/admin/customers/999999")
    assert r.status_code == 404, r.text


def test_admin_customer_duplicate_email(client):
    cookies = _admin_login(client)
    client.post(
        "/api/customer/auth/register",
        json={"username": "cust1", "email": "cust1@example.com", "password": "secret1234"},
    )
    customer = None
    with session_scope() as db:
        customer = db.execute(select(CustomerUser).where(CustomerUser.username == "cust1")).scalars().first()
    # create a second customer
    client.post(
        "/api/customer/auth/register",
        json={"username": "cust2", "email": "cust2@example.com", "password": "secret1234"},
    )
    csrf = cookies.get("fd_csrf")
    r = client.patch(
        f"/api/admin/customers/{customer.id}",
        json={"email": "cust2@example.com"},
        headers={"X-CSRF-Token": csrf},
        cookies=cookies,
    )
    assert r.status_code == 409, r.text
