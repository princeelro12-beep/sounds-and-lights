"""Pytest configuration and shared fixtures."""

from __future__ import annotations

import os
from pathlib import Path

# Force an isolated SQLite database for tests — must be set BEFORE any app import.
# (Only the test database files are ever deleted; your dev database is untouched.)
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["ADMIN_PASSWORD"] = "admin12345"
os.environ["SEED_DEMO_DATA"] = "false"
os.environ["SMTP_HOST"] = ""
os.environ["LLM_PROVIDER"] = "rule"
os.environ["XAI_API_KEY"] = ""
os.environ["CHAT_RATE_LIMIT_PER_MINUTE"] = "0"  # tests share one process; a dedicated test covers the limit

import app.main  # noqa: E402,F401  (ensures the app object exists)
import pytest  # noqa: E402
from app.core.config import BASE_DIR  # noqa: E402
from app.core.database import engine  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

_DB_FILES = ["test.db", "test.db-wal", "test.db-shm"]


@pytest.fixture
def client():
    """A fresh TestClient with a freshly seeded database for every test."""
    engine.dispose()  # release any pooled SQLite connections (file lock)
    for name in _DB_FILES:
        path = BASE_DIR / name
        if path.exists():
            path.unlink()
        if Path(name).exists():
            Path(name).unlink()
    with TestClient(app.main.app) as c:
        yield c
