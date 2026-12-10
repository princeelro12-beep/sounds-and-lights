"""Pytest configuration and shared fixtures."""

from __future__ import annotations

from pathlib import Path

import app.main  # noqa: F401  (ensures the app object exists)
import pytest
from app.core.database import engine
from fastapi.testclient import TestClient

_DB_FILES = ["force_dynamic.db", "force_dynamic.db-wal", "force_dynamic.db-shm"]


@pytest.fixture
def client():
    """A fresh TestClient with a freshly seeded database for every test."""
    engine.dispose()  # release any pooled SQLite connections (file lock)
    for name in _DB_FILES:
        p = Path(name)
        if p.exists():
            p.unlink()
    with TestClient(app.main.app) as c:
        yield c
