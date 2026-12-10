"""Email notifications with SMTP backend and console fallback.

When SMTP is not configured the sender writes messages to the application log
instead of attempting delivery, so the app runs fully without any mail server.

The ``notify_*`` helpers are safe to call from FastAPI ``BackgroundTasks``:
they never raise, so a mail outage can't break a booking.
"""

from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape

from app.core.config import settings
from app.core.time_utils import format_date_long, format_time12

logger = logging.getLogger(__name__)

_STATUS_COPY = {
    "pending": "We've received your request and are reviewing it.",
    "confirmed": "Great news — your booking is confirmed! Your equipment is reserved.",
    "rejected": (
        "Unfortunately we can't accommodate this booking. "
        "Please reach out and we'll help you find an alternative."
    ),
    "cancelled": "Your booking has been cancelled and the equipment released.",
    "completed": "Thanks for choosing us — we hope your event was a hit!",
}


class EmailSender:
    def __init__(self) -> None:
        self.smtp_enabled = settings.smtp_enabled

    def send(
        self,
        to: str,
        subject: str,
        *,
        html_body: str | None = None,
        text_body: str | None = None,
    ) -> bool:
        if self.smtp_enabled:
            return self._send_smtp(to, subject, html_body, text_body)
        return self._send_console(to, subject, html_body, text_body)

    def _send_console(
        self,
        to: str,
        subject: str,
        html_body: str | None,
        text_body: str | None,
    ) -> bool:
        logger.info("EMAIL (console backend) to=%s subject=%s", to, subject)
        if text_body:
            logger.info("---- message text ----\n%s\n----------------------", text_body)
        if html_body and not text_body:
            logger.info("---- message html ----\n%s\n----------------------", html_body)
        return True

    def _send_smtp(
        self,
        to: str,
        subject: str,
        html_body: str | None,
        text_body: str | None,
    ) -> bool:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = settings.smtp_from
            msg["To"] = to
            if text_body:
                msg.attach(MIMEText(text_body, "plain", "utf-8"))
            if html_body:
                msg.attach(MIMEText(html_body, "html", "utf-8"))
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                if settings.smtp_use_tls:
                    server.starttls()
                if settings.smtp_user and settings.smtp_password:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.sendmail(settings.smtp_from, [to], msg.as_string())
            logger.info("EMAIL (smtp) to=%s subject=%s", to, subject)
            return True
        except Exception:
            logger.exception("Failed to send email to %s", to)
            return False


email_sender = EmailSender()


# ------------------------------------------------------------------ helpers
def _when(booking) -> str:
    return (
        f"{format_date_long(booking.event_date)}, "
        f"{format_time12(booking.start_time)} – {format_time12(booking.end_time)}"
    )


def _manage_url(booking) -> str:
    from app.services.booking_service import booking_manage_url

    return booking_manage_url(booking, absolute=True)


def _html_shell(title: str, intro: str, rows: list[tuple[str, str]], cta_url: str, cta_label: str) -> str:
    row_html = "".join(
        f'<tr><td style="padding:6px 0;color:#64748b">{escape(k)}</td>'
        f'<td style="padding:6px 0;text-align:right;font-weight:600;color:#0f172a">{escape(v)}</td></tr>'
        for k, v in rows
    )
    return f"""<!doctype html><html><body style="margin:0;background:#f8fafc;font-family:Segoe UI,Arial,sans-serif">
<div style="max-width:560px;margin:0 auto;padding:24px">
  <div style="background:#0b0b12;color:#fff;border-radius:16px 16px 0 0;padding:20px 24px">
    <div style="font-weight:800;font-size:18px">{escape(settings.app_name)}</div>
    <div style="color:#fbbf24;font-size:13px">{escape(settings.app_tagline)}</div>
  </div>
  <div style="background:#fff;border:1px solid #e2e8f0;border-top:0;border-radius:0 0 16px 16px;padding:24px">
    <h1 style="font-size:20px;margin:0 0 8px;color:#0f172a">{escape(title)}</h1>
    <p style="color:#334155;line-height:1.6;margin:0 0 16px">{escape(intro)}</p>
    <table style="width:100%;border-collapse:collapse;font-size:14px">{row_html}</table>
    <p style="margin:24px 0 8px"><a href="{escape(cta_url)}"
       style="background:#f59e0b;color:#0b0b12;text-decoration:none;
       font-weight:700;padding:12px 20px;border-radius:10px;display:inline-block">{escape(cta_label)}</a></p>
    <p style="color:#64748b;font-size:12px;margin-top:24px">Questions? Call {escape(settings.contact_phone)} or reply to
       {escape(settings.contact_email)}.</p>
  </div>
</div></body></html>"""


# -------------------------------------------------------------- customer mail
def send_booking_confirmation(to: str, booking) -> bool:
    """Send a booking-received confirmation to the customer."""
    money = settings.format_money
    subject = f"{settings.app_name} — Booking {booking.reference} received"
    rows = [
        ("Reference", booking.reference),
        ("Package", booking.package_name),
        ("When", _when(booking)),
        ("Total", money(booking.total)),
        ("Deposit to confirm", money(booking.deposit_amount)),
    ]
    url = _manage_url(booking)
    intro = (
        f"Hi {booking.customer_name}, thanks for your booking request! {_STATUS_COPY['pending']} "
        f"Your equipment is held for {settings.pending_hold_hours} hours while we confirm."
    )
    text_body = (
        f"Hi {booking.customer_name},\n\n"
        f"We've received your booking for the {booking.package_name} on {_when(booking)}.\n"
        f"Reference: {booking.reference}\n"
        f"Status: {booking.status.value}\n"
        f"Total: {money(booking.total)} (deposit {money(booking.deposit_amount)} to confirm).\n\n"
        f"View or manage your booking: {url}\n\n"
        f"We'll review and confirm your booking shortly.\n\n— {settings.app_name}"
    )
    html_body = _html_shell("We've got your booking request", intro, rows, url, "View my booking")
    return email_sender.send(to, subject, text_body=text_body, html_body=html_body)


def send_booking_status_change(to: str, booking, note: str | None = None) -> bool:
    """Notify the customer of a status change (confirmed / rejected / cancelled / completed)."""
    money = settings.format_money
    status = booking.status.value
    subject = f"{settings.app_name} — Booking {booking.reference} is now {status}"
    url = _manage_url(booking)
    intro = f"Hi {booking.customer_name}, {_STATUS_COPY.get(status, 'Your booking has been updated.')}"
    if note:
        intro += f" Note from our team: {note}"
    rows = [
        ("Reference", booking.reference),
        ("Package", booking.package_name),
        ("When", _when(booking)),
        ("Status", status.title()),
        ("Total", money(booking.total)),
    ]
    text_body = (
        f"Hi {booking.customer_name},\n\n"
        f"Your booking for the {booking.package_name} on {_when(booking)} has been updated.\n"
        f"Reference: {booking.reference}\n"
        f"Status: {status}\n"
        f"Total: {money(booking.total)}\n"
    )
    if note:
        text_body += f"\nNote: {note}\n"
    text_body += f"\nView your booking: {url}\n\n— {settings.app_name}"
    html_body = _html_shell(f"Booking {status}", intro, rows, url, "View booking")
    return email_sender.send(to, subject, text_body=text_body, html_body=html_body)


def send_admin_new_booking_alert(booking) -> bool:
    if not settings.admin_email:
        return False
    subject = f"New booking request {booking.reference} — {booking.package_name}"
    text_body = (
        f"New booking request from {booking.customer_name} <{booking.customer_email}>\n"
        f"Package: {booking.package_name}\nWhen: {_when(booking)}\n"
        f"Guests: {booking.guest_count or '—'}\nTotal: {settings.format_money(booking.total)}\n\n"
        f"Review it: {settings.base_url}/admin/bookings?q={booking.reference}"
    )
    return email_sender.send(settings.admin_email, subject, text_body=text_body)


# ------------------------------------------------------- background-safe API
def notify_booking_created(booking) -> None:
    try:
        send_booking_confirmation(booking.customer_email, booking)
        send_admin_new_booking_alert(booking)
    except Exception:  # pragma: no cover - never let mail break a request
        logger.exception("booking-created notification failed for %s", getattr(booking, "reference", "?"))


def notify_status_changed(booking, note: str | None = None) -> None:
    try:
        send_booking_status_change(booking.customer_email, booking, note=note)
    except Exception:  # pragma: no cover
        logger.exception("status notification failed for %s", getattr(booking, "reference", "?"))
