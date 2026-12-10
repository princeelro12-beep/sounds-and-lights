"""Calendar export for bookings: Google Calendar links and .ics files (Apple, Outlook…)."""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlencode

from app.core.config import settings
from app.core.time_utils import utcnow
from app.models.booking import Booking

_ICS_FORMAT = "%Y%m%dT%H%M%SZ"


def _utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime(_ICS_FORMAT)


def _location(booking: Booking) -> str:
    return ", ".join(part for part in (booking.venue_name, booking.venue_address) if part)


def _description(booking: Booking, manage_url: str) -> str:
    return (
        f"{booking.package_name} from {settings.app_name}.\n"
        f"Booking reference: {booking.reference}\n"
        f"Our crew arrives before the event to set up.\n"
        f"Manage your booking: {manage_url}"
    )


def google_calendar_url(booking: Booking, manage_url: str) -> str:
    params = {
        "action": "TEMPLATE",
        "text": f"{booking.package_name} — {settings.app_name}",
        "dates": f"{_utc(booking.start_at)}/{_utc(booking.end_at)}",
        "details": _description(booking, manage_url),
        "location": _location(booking),
    }
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def build_ics(booking: Booking, manage_url: str) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//{_escape(settings.app_name)}//Bookings//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{booking.reference}@{settings.app_name.lower().replace(' ', '-')}",
        f"DTSTAMP:{_utc(utcnow())}",
        f"DTSTART:{_utc(booking.start_at)}",
        f"DTEND:{_utc(booking.end_at)}",
        f"SUMMARY:{_escape(booking.package_name + ' — ' + settings.app_name)}",
        f"DESCRIPTION:{_escape(_description(booking, manage_url))}",
        f"LOCATION:{_escape(_location(booking))}",
        f"URL:{manage_url}",
        "BEGIN:VALARM",
        "TRIGGER:-P1D",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_escape('Tomorrow: ' + booking.package_name)}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"
