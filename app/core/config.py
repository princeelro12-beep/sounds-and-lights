"""Application settings loaded from environment / .env file.

Every setting is overridable via an environment variable of the same name
(case-insensitive).  See ``.env.example`` for the full catalogue.
"""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------ app
    app_name: str = "Force Dynamic Pro"
    app_tagline: str = "Professional Sound & Lights Rental"
    app_description: str = (
        "Online booking, reservation and availability management for Force Dynamic Pro sound and lighting rental."
    )
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000

    # ------------------------------------------------------------- database
    database_url: str = "sqlite:///./force_dynamic.db"
    db_echo: bool = False
    db_busy_timeout_ms: int = 5000

    # -------------------------------------------------------------- security
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    admin_username: str = "admin"
    admin_password: str = "admin12345"
    admin_email: str = "admin@forcedynamic.pro"
    session_ttl_hours: int = 12
    cookie_secure: bool = False
    cookie_name: str = "fd_admin_session"
    customer_cookie_name: str = "fd_customer_session"

    # ---------------------------------------------------------------- policy
    default_timezone: str = "America/New_York"
    tax_rate: float = 0.08
    pending_hold_hours: int = 48
    free_cancel_hours: int = 72
    deposit_rate: float = 0.30
    min_lead_time_hours: int = 12
    max_booking_days_ahead: int = 730
    default_event_hours: float = 4.0
    business_open_hour: int = 6
    business_close_hour: int = 26

    # ------------------------------------------------------------------- llm
    llm_provider: str = "auto"  # auto | openai | langchain | rule
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = "gpt-4o-mini"
    langchain_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 20.0
    llm_confidence_threshold: float = 0.45

    # ------------------------------------------------------------------ smtp
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "bookings@forcedynamic.pro"
    smtp_use_tls: bool = True

    # ------------------------------------------------------------------ sms
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from: str = ""

    # ----------------------------------------------------------------- site
    contact_phone: str = "+1 (555) 014-2200"
    contact_email: str = "bookings@forcedynamic.pro"
    contact_address: str = "1247 Industrial Parkway, Riverside, NY 10027"
    service_area: str = "Within 120 miles of Riverside, NY — longer distances quoted on request."
    business_hours: str = "Mon–Sat 8:00 AM – 10:00 PM · Load-in windows available from 6:00 AM"

    @field_validator("llm_provider")
    @classmethod
    def _normalise_provider(cls, value: str) -> str:
        value = (value or "auto").strip().lower()
        if value not in {"auto", "openai", "langchain", "rule"}:
            return "auto"
        return value

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgresql", "postgres"))

    @property
    def llm_enabled(self) -> bool:
        """True when a real LLM provider is configured and usable."""
        if self.llm_provider == "rule":
            return False
        return bool(self.openai_api_key)

    @property
    def smtp_enabled(self) -> bool:
        return bool(self.smtp_host)

    @property
    def sms_enabled(self) -> bool:
        return bool(self.twilio_account_sid and self.twilio_auth_token and self.twilio_from)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
