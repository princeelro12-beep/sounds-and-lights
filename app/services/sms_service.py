"""Optional SMS notifications (Twilio-compatible).

Degrades gracefully when Twilio credentials or the ``twilio`` package are not
configured — no messages are sent and the failure is logged only.
"""

from __future__ import annotations

import logging

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_sms(to: str, body: str) -> bool:
    """Send an SMS message. Returns True when delivery was attempted successfully."""
    if not settings.sms_enabled:
        logger.debug("SMS disabled; not sending to %s", to)
        return False
    try:
        from twilio.rest import Client  # type: ignore

        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        client.messages.create(body=body, from_=settings.twilio_from, to=to)
        logger.info("SMS sent to %s", to)
        return True
    except ImportError:
        logger.warning("twilio package not installed; SMS to %s not sent", to)
        return False
    except Exception:
        logger.exception("Failed to send SMS to %s", to)
        return False
