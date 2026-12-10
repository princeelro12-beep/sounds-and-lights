"""Timezone-aware date/time helpers.

The reservation engine stores every instant in UTC.  Customer-facing dates and
times are entered in the venue's local timezone (an IANA zone name), which
keeps the system correct across daylight-saving transitions.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import settings

UTC = timezone.utc


def utcnow() -> datetime:
    """Current time as an aware UTC datetime."""
    return datetime.now(UTC)


def get_tz(name: str | None = None) -> ZoneInfo:
    """Resolve an IANA timezone name, falling back to the configured default."""
    candidate = (name or settings.default_timezone).strip()
    try:
        return ZoneInfo(candidate)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return ZoneInfo(settings.default_timezone)


def is_valid_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return False
    return True


def localize(d: date, t: time, tz: str | None = None) -> datetime:
    """Combine a local date and time into a timezone-aware datetime."""
    return datetime.combine(d, t.replace(tzinfo=None), tzinfo=get_tz(tz))


def to_utc(d: date, t: time, tz: str | None = None) -> datetime:
    """Convert a local date/time in ``tz`` to an aware UTC datetime."""
    return localize(d, t, tz).astimezone(UTC)


def resolve_window(
    event_date: date,
    start_time: str | time,
    end_time: str | time,
    tz: str | None = None,
) -> tuple[datetime, datetime]:
    """Resolve an event into ``(start_utc, end_utc)``.

    A local end time that is not after the start time is treated as an
    overnight event and rolls into the following day.
    """
    if isinstance(start_time, str):
        start_time = time.fromisoformat(start_time)
    if isinstance(end_time, str):
        end_time = time.fromisoformat(end_time)
    if isinstance(event_date, str):
        event_date = date.fromisoformat(event_date)
    start_local = localize(event_date, start_time, tz)
    end_date = event_date
    if end_time <= start_time:
        end_date = event_date + timedelta(days=1)
    end_local = localize(end_date, end_time, tz)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def to_local(dt: datetime, tz: str | None = None) -> datetime:
    """Render an aware datetime in the given timezone."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(get_tz(tz))


def format_time12(t: time | datetime | str | None) -> str:
    """Render a time as ``6:30 PM`` (portable: no ``%-I``, which Windows rejects)."""
    if t is None or t == "":
        return ""
    if isinstance(t, str):
        try:
            t = time.fromisoformat(t)
        except ValueError:
            return t
    hour = t.hour % 12 or 12
    suffix = "AM" if t.hour < 12 else "PM"
    return f"{hour}:{t.minute:02d} {suffix}"


def format_date_long(d: date | datetime | str | None) -> str:
    """Render a date as ``Sat, Dec 20, 2026``."""
    if d is None or d == "":
        return ""
    if isinstance(d, str):
        try:
            d = date.fromisoformat(d[:10])
        except ValueError:
            return d
    return f"{d.strftime('%a, %b')} {d.day}, {d.year}"


def format_local(dt: datetime, tz: str | None = None) -> str:
    """Human-friendly local rendering of an instant, e.g. ``Sat, Dec 20, 2026 · 6:00 PM``."""
    local = to_local(dt, tz)
    return f"{format_date_long(local)} · {format_time12(local)}"


def hours_between(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / 3600.0


def ensure_aware(dt: datetime) -> datetime:
    """Treat naive datetimes as UTC; they are stored as UTC throughout."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def add_minutes(dt: datetime, minutes: int) -> datetime:
    return dt + timedelta(minutes=minutes)


def date_range(start: date, days: int) -> list[date]:
    return [start + timedelta(days=offset) for offset in range(days)]
