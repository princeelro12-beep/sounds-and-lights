"""Entity extraction for the chatbot.

Pure-Python parsing of dates, times, guest counts, contact details, package
names and promo codes from free-form user input.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, time, timedelta

WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
MONTHS = {name.lower(): index for index, name in enumerate(calendar.month_name) if index}
MONTHS.update({name.lower(): index for index, name in enumerate(calendar.month_abbr) if index})

_TIME_RE = re.compile(
    r"\b(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<meridian>am|pm|a\.m\.|p\.m\.)?\b",
    re.IGNORECASE,
)
_GUESTS_RE = re.compile(r"(\d{1,4})\s*(?:guest|guests|people|pax|attendees)", re.IGNORECASE)
_NAME_RE = re.compile(
    r"\b(?:my name is|i am|i'?m|this is)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})\b",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(\+?\d[\d\s\-()]{7,}\d)")
_PROMO_RE = re.compile(r"\b(?=[A-Z0-9]*[0-9])(?=[A-Z0-9]*[A-Z])[A-Z0-9]{3,}\b")
_PROMO_CONTEXT_RE = re.compile(
    r"\b(?:promo|coupon|voucher|discount)(?:\s*code)?\s*(?:is|:|=|-)?\s*([A-Za-z0-9_-]{3,40})\b",
    re.IGNORECASE,
)
_DATE_TOKEN_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _to_24(hour: int, minute: int, meridian: str | None) -> tuple[int, int]:
    if meridian:
        m = meridian.lower().replace(".", "").strip()
        if m in ("pm", "p") and hour != 12:
            hour += 12
        if m in ("am", "a") and hour == 12:
            hour = 0
    return hour, minute


def parse_times(text: str) -> list[str]:
    """Return all clock times found in the text, in order (24-hour HH:MM)."""
    out = []
    for match in _TIME_RE.finditer(text):
        if match.group("meridian") is None and match.group("minute") is None:
            continue  # bare hour (e.g. inside a date) is not a time
        hour = int(match.group("hour"))
        minute = int(match.group("minute") or 0)
        hour, minute = _to_24(hour, minute, match.group("meridian"))
        out.append(f"{hour % 24:02d}:{minute:02d}")
    return out


def parse_time(text: str) -> time | None:
    text_l = text.strip().lower()
    if text_l in ("noon", "midday"):
        return time(12, 0)
    if text_l == "midnight":
        return time(0, 0)
    times = parse_times(text)
    if not times:
        return None
    parts = times[0].split(":")
    return time(int(parts[0]), int(parts[1]))


def parse_date(text: str, reference: date | None = None) -> date | None:
    reference = reference or date.today()
    text = text.strip().lower()

    if text in ("today",):
        return reference
    if text in ("tomorrow",):
        return reference + timedelta(days=1)
    if text in ("tonight",):
        return reference

    # ISO: 2026-10-25 (anywhere in the text)
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None

    # 10/25 or 10/25/2026 (as a standalone token)
    match = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", text)
    if match:
        m, d, y = int(match.group(1)), int(match.group(2)), match.group(3)
        year = int(y) if y else reference.year
        if year < 100:
            year += 2000
        try:
            return date(year, m, d)
        except ValueError:
            return None

    # "october 25" / "oct 25" / "25 october"
    match = re.search(r"\b([a-z]+)\s+(\d{1,2})\b", text)
    if match:
        month = MONTHS.get(match.group(1))
        day = int(match.group(2))
        if month:
            try:
                return date(reference.year, month, day)
            except ValueError:
                return None
    match = re.search(r"\b(\d{1,2})\s+([a-z]+)\b", text)
    if match:
        day = int(match.group(1))
        month = MONTHS.get(match.group(2))
        if month:
            try:
                return date(reference.year, month, day)
            except ValueError:
                return None

    # "next friday" / "this saturday"
    match = re.search(
        r"\b(next|this)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        text,
    )
    if match:
        modifier, weekday = match.group(1), WEEKDAYS[match.group(2)]
        days_ahead = (weekday - reference.weekday()) % 7
        if modifier == "next" and days_ahead == 0:
            days_ahead = 7
        return reference + timedelta(days=days_ahead)

    return None


def parse_guests(text: str) -> int | None:
    match = _GUESTS_RE.search(text)
    if match:
        return int(match.group(1))
    return None


def parse_email(text: str) -> str | None:
    match = _EMAIL_RE.search(text)
    return match.group(0) if match else None


def parse_phone(text: str) -> str | None:
    for match in _PHONE_RE.finditer(text):
        candidate = match.group(0)
        if _DATE_TOKEN_RE.fullmatch(candidate):
            continue  # an ISO date, already captured as the event date
        return candidate
    return None


def parse_promo(text: str) -> str | None:
    """Only treat a token as a promo code when the user says so ("promo code X").

    Matching any letter+digit token caught things like "6PM" and "10PM".
    """
    match = _PROMO_CONTEXT_RE.search(text)
    if not match:
        return None
    code = match.group(1).upper()
    said_code = "code" in match.group(0).lower()
    return code if said_code or any(ch.isdigit() for ch in code) else None


def extract_entities(text: str, intent: str = "") -> dict:
    entities: dict = {}
    d = parse_date(text)
    if d:
        entities["date"] = d.isoformat()
    times = parse_times(text)
    if times:
        entities["start_time"] = times[0]
        if len(times) >= 2:
            entities["end_time"] = times[1]
    g = parse_guests(text)
    if g:
        entities["guests"] = g
    e = parse_email(text)
    if e:
        entities["email"] = e
    p = parse_phone(text)
    if p:
        entities["phone"] = p
    promo = parse_promo(text)
    if promo:
        entities["promo_code"] = promo
    name = parse_name(text)
    if name:
        entities["name"] = name
    return entities


def parse_name(text: str) -> str | None:
    match = _NAME_RE.search(text)
    if match:
        return match.group(1)
    return None
