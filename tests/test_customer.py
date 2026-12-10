"""Customer account: register, login, profile, password, bookings."""

from __future__ import annotations

from helpers import FUTURE_DATE

from datetime import datetime, time

from sqlalchemy import select

from app.core.database import session_scope
from app.models.booking import Booking
from app.models.customer import CustomerUser
from app.models.package import Package
from app.models.enums import BookingSource, BookingStatus


def _register(client, username="alice", email="alice@example.com", password="secret1234"):
    return client.post(
        "/api/customer/auth/register",
        json={"username": username, "email": email, "password": password, "full_name": "Alice Smith"},
    )


def test_register_success(client):
    r = _register(client)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["username"] == "alice"
    assert body["email"] == "alice@example.com"
    assert body["full_name"] == "Alice Smith"
    assert body["is_active"] is True
    assert body["is_verified"] is False
    # session cookie set
    assert client.cookies.get("fd_customer_session") is not None


def test_register_duplicate(client):
    _register(client)
    r = _register(client)
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "conflict"


def test_register_short_password(client):
    r = client.post(
        "/api/customer/auth/register",
        json={"username": "bob", "email": "bob@example.com", "password": "short"},
    )
    assert r.status_code == 422, r.text


def test_login_success(client):
    _register(client)
    r = client.post(
        "/api/customer/auth/login",
        json={"username": "alice", "password": "secret1234"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    assert r.json()["customer"]["role"] == "customer"
    assert client.cookies.get("fd_customer_session") is not None


def test_login_bad_credentials(client):
    _register(client)
    r = client.post(
        "/api/customer/auth/login",
        json={"username": "alice", "password": "wrong"},
    )
    assert r.status_code == 401, r.text


def test_login_inactive_account(client):
    _register(client)
    with session_scope() as db:
        customer = db.execute(select(CustomerUser).where(CustomerUser.username == "alice")).scalars().first()
        customer.is_active = False
    r = client.post(
        "/api/customer/auth/login",
        json={"username": "alice", "password": "secret1234"},
    )
    assert r.status_code == 401, r.text


def test_me_requires_auth(client):
    r = client.get("/api/customer/auth/me")
    assert r.status_code == 401, r.text


def test_me_authenticated(client):
    _register(client)
    r = client.get("/api/customer/auth/me")
    assert r.status_code == 200, r.text
    assert r.json()["username"] == "alice"


def test_update_profile(client):
    _register(client)
    r = client.patch(
        "/api/customer/profile",
        json={"full_name": "Alice Updated", "email": "alice.new@example.com"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["full_name"] == "Alice Updated"
    assert r.json()["email"] == "alice.new@example.com"


def test_change_password(client):
    _register(client)
    r = client.post(
        "/api/customer/profile/change-password",
        json={"current_password": "secret1234", "new_password": "newpass1234"},
    )
    assert r.status_code == 200, r.text
    # old password no longer works
    r = client.post(
        "/api/customer/auth/login",
        json={"username": "alice", "password": "secret1234"},
    )
    assert r.status_code == 401
    # new password works
    r = client.post(
        "/api/customer/auth/login",
        json={"username": "alice", "password": "newpass1234"},
    )
    assert r.status_code == 200


def test_logout(client):
    _register(client)
    r = client.post("/api/customer/auth/logout")
    assert r.status_code == 200, r.text
    assert client.cookies.get("fd_customer_session") is None


def test_list_my_bookings_empty(client):
    _register(client)
    r = client.get("/api/customer/bookings")
    assert r.status_code == 200, r.text
    assert r.json() == []


def test_list_my_bookings_linked(client):
    _register(client)
    with session_scope() as db:
        customer = db.execute(select(CustomerUser).where(CustomerUser.username == "alice")).scalars().first()
        package = db.execute(select(Package)).scalars().first()
        start = datetime(2026, 12, 20, 18, 0, 0)
        end = datetime(2026, 12, 20, 22, 0, 0)
        db.add(
            Booking(
                reference="FDP-TEST1",
                customer_name="Alice Smith",
                customer_email="alice@example.com",
                customer_user_id=customer.id,
                package_id=package.id,
                package_name=package.name,
                package_price=package.base_price,
                event_date=FUTURE_DATE,
                start_time=time(18, 0),
                end_time=time(22, 0),
                timezone="America/New_York",
                start_at=start,
                end_at=end,
                hold_start_at=start,
                hold_end_at=end,
                status=BookingStatus.PENDING,
                source=BookingSource.WEB,
                total=100.00,
            )
        )
    r = client.get("/api/customer/bookings")
    assert r.status_code == 200, r.text
    bookings = r.json()
    assert len(bookings) == 1
    assert bookings[0]["reference"] == "FDP-TEST1"
