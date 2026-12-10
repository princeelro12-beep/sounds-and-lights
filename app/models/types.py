"""Custom SQLAlchemy column types.

``UtcDateTime`` guarantees that every stored instant is UTC and that the
on-disk representation has a *fixed width*, so lexicographic string comparison
(what SQLite performs under the hood) is identical to chronological
comparison.

SQLAlchemy's stock SQLite ``DATETIME`` renders ``isoformat()``, which omits
the fractional part when it is zero.  That makes ``18:30:00`` sort *after*
``18:30:00.000000``, which would silently corrupt the overlap queries used by
the reservation engine.  Storing ``YYYY-MM-DD HH:MM:SS.ffffff`` avoids that
entirely, and on PostgreSQL the same type maps to a native ``TIMESTAMPTZ``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, String
from sqlalchemy.engine.interfaces import Dialect
from sqlalchemy.types import TypeDecorator

_STORAGE_FORMAT = "%Y-%m-%d %H:%M:%S.%f"
_STORAGE_LENGTH = 26


class UtcDateTime(TypeDecorator):
    """A timezone-aware UTC timestamp with a deterministic on-disk format."""

    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect):
        if dialect.name == "sqlite":
            # Fixed-width text keeps string comparison equivalent to time comparison.
            return dialect.type_descriptor(String(_STORAGE_LENGTH))
        return dialect.type_descriptor(DateTime(timezone=True))

    def bind_processor(self, dialect: Dialect):
        def process(value: datetime | None):
            if value is None:
                return None
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            value = value.astimezone(timezone.utc)
            if dialect.name == "sqlite":
                return value.strftime(_STORAGE_FORMAT)
            return value

        return process

    def result_processor(self, dialect: Dialect, coltype: object):
        def process(value):
            if value is None:
                return None
            if isinstance(value, str):
                value = datetime.strptime(value, _STORAGE_FORMAT).replace(tzinfo=timezone.utc)
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)

        return process
