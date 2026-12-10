"""Password hashing, signed tokens and CSRF helpers.

Implemented with the standard library only:

* passwords use PBKDF2-HMAC-SHA256 (no native ``bcrypt`` build required);
* session and CSRF tokens are HMAC-SHA256 signed payloads;
* every comparison uses :func:`hmac.compare_digest`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any

PBKDF2_ITERATIONS = 240_000
PBKDF2_ALGORITHM = "pbkdf2_sha256"
_TOKEN_SEPARATOR = "."


# --------------------------------------------------------------------- base64
def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


# ------------------------------------------------------------------ passwords
def hash_password(password: str, *, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Return a self-describing password hash: ``algo$iterations$salt$digest``."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{PBKDF2_ALGORITHM}${iterations}${_b64encode(salt)}${_b64encode(digest)}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time password verification."""
    if not password or not stored_hash:
        return False
    try:
        algorithm, iterations_raw, salt_raw, digest_raw = stored_hash.split("$")
        if algorithm != PBKDF2_ALGORITHM:
            return False
        iterations = int(iterations_raw)
        salt = _b64decode(salt_raw)
        expected = _b64decode(digest_raw)
    except (ValueError, TypeError):
        return False

    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


# --------------------------------------------------------------------- tokens
def sign_payload(payload: dict[str, Any], *, secret: str, expires_in_seconds: int) -> str:
    """Sign a JSON payload into a compact, tamper-evident token."""
    body = dict(payload)
    body["exp"] = int(time.time()) + int(expires_in_seconds)
    body.setdefault("iat", int(time.time()))
    raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded = _b64encode(raw)
    signature = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{encoded}{_TOKEN_SEPARATOR}{signature}"


def verify_payload(token: str, *, secret: str) -> dict[str, Any] | None:
    """Return the payload of a valid, unexpired token, otherwise ``None``."""
    if not token or _TOKEN_SEPARATOR not in token:
        return None
    encoded, _, signature = token.partition(_TOKEN_SEPARATOR)
    expected = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_b64decode(encoded))
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    if int(payload.get("exp", 0)) < time.time():
        return None
    return payload


def random_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def constant_time_equals(left: str, right: str) -> bool:
    if not left or not right:
        return False
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


# ----------------------------------------------------------------------- csrf
def generate_csrf_token(*, secret: str, ttl_seconds: int = 43_200) -> str:
    """Create a signed CSRF token suitable for the double-submit pattern."""
    return sign_payload({"nonce": random_token(16)}, secret=secret, expires_in_seconds=ttl_seconds)


def verify_csrf_token(token: str, *, secret: str) -> bool:
    return verify_payload(token, secret=secret) is not None
