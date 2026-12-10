"""Shared test helpers."""

from __future__ import annotations

from datetime import date, timedelta

#: a date comfortably inside the booking window (past the lead time, before the max horizon)
FUTURE_DATE: date = date.today() + timedelta(days=45)
FUTURE_ISO: str = FUTURE_DATE.isoformat()
