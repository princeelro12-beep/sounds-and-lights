"""Email notifications with SMTP backend and console fallback.

When SMTP is not configured the sender writes messages to the application log
instead of attempting delivery, so the app runs fully without any mail server.
"""

from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import settings

logger = logging.getLogger(__name__)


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
        if html_body:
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
                msg.attach(MIMEText(text_body, "plain"))
            if html_body:
                msg.attach(MIMEText(html_body, "html"))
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


def send_booking_confirmation(to: str, booking) -> bool:
    """Send a booking-received confirmation to the customer."""
    subject = f"Force Dynamic Pro — Booking {booking.reference} received"
    text_body = (
        f"Hi {booking.customer_name},\n\n"
        f"We've received your booking for the {booking.package_name} "
        f"on {booking.event_date} from {booking.start_time} to {booking.end_time}.\n"
        f"Reference: {booking.reference}\n"
        f"Status: {booking.status.value}\n"
        f"Total: ${booking.total:.2f} (deposit ${booking.deposit_amount:.2f} due).\n\n"
        f"We'll review and confirm your booking shortly.\n\n— Force Dynamic Pro"
    )
    return email_sender.send(to, subject, text_body=text_body)


def send_booking_status_change(to: str, booking, note: str | None = None) -> bool:
    """Notify the customer of a status change (confirmed / rejected / cancelled / completed)."""
    subject = f"Force Dynamic Pro — Booking {booking.reference} is now {booking.status.value}"
    text_body = (
        f"Hi {booking.customer_name},\n\n"
        f"Your booking for the {booking.package_name} on {booking.event_date} "
        f"from {booking.start_time} to {booking.end_time} has been updated.\n"
        f"Reference: {booking.reference}\n"
        f"Status: {booking.status.value}\n"
        f"Total: ${booking.total:.2f}\n"
    )
    if note:
        text_body += f"\nNote: {note}\n"
    text_body += "\n— Force Dynamic Pro"
    return email_sender.send(to, subject, text_body=text_body)
