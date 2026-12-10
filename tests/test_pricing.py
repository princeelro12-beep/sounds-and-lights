"""Server-side quote math: pricing, promos, tax, deposit."""

from __future__ import annotations

from decimal import Decimal

from app.core.database import session_scope
from app.services.catalog_service import get_package
from app.services.pricing_service import compute_quote, package_price


def test_flat_pricing(client):
    with session_scope() as session:
        pkg = get_package(session, "acoustic-set")
        assert package_price(pkg, 100) == pkg.base_price


def test_per_guest_pricing(client):
    with session_scope() as session:
        pkg = get_package(session, "dj-party-package")
        # per_guest: base + max(0, guests - min) * per_guest
        expected = pkg.base_price + Decimal("4.50") * (100 - pkg.min_guests)
        assert package_price(pkg, 100) == expected
        assert package_price(pkg, 50) == pkg.base_price  # below min


def test_quote_endpoint(client):
    r = client.post("/api/bookings/quote", json={"package_slug": "acoustic-set", "guest_count": 50})
    assert r.status_code == 200
    q = r.json()
    assert q["total"] > 0
    assert q["deposit_amount"] > 0
    assert q["balance_due"] == q["total"] - q["deposit_amount"]


def test_promo_percent(client):
    with session_scope() as session:
        pkg = get_package(session, "dj-party-package")
        quote = compute_quote(session, package=pkg, guest_count=300, promo_code="WELCOME10")
        assert quote["discount"] > 0
        assert quote["promo_code"] == "WELCOME10"


def test_promo_unknown(client):
    with session_scope() as session:
        pkg = get_package(session, "acoustic-set")
        quote = compute_quote(session, package=pkg, guest_count=200, promo_code="NOPE")
        assert quote["discount"] == Decimal("0")
