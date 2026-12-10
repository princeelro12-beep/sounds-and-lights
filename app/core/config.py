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
    debug: bool = True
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
    llm_provider: str = "auto"  # auto | grok | openai | langchain | rule
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = "gpt-4o-mini"
    langchain_model: str = "gpt-4o-mini"
    #: xAI Grok (OpenAI-compatible API) — https://console.x.ai
    xai_api_key: str = ""
    xai_base_url: str = "https://api.x.ai/v1"
    xai_model: str = "grok-4.3"
    llm_timeout_seconds: float = 20.0
    llm_confidence_threshold: float = 0.45
    #: messages per minute one visitor may send to the AI assistant (protects your API bill)
    chat_rate_limit_per_minute: int = 12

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
    #: public URL used to build links in emails (e.g. https://book.example.com)
    site_url: str = ""

    # ------------------------------------------------------------- currency
    currency_code: str = "PHP"
    currency_symbol: str = "₱"
    currency_locale: str = "en-PH"

    # ----------------------------------------------------------------- seed
    #: create sample customers + bookings on an empty database (handy for demos)
    seed_demo_data: bool = True

    @field_validator("llm_provider")
    @classmethod
    def _normalise_provider(cls, value: str) -> str:
        value = (value or "auto").strip().lower()
        if value == "xai":
            value = "grok"
        if value not in {"auto", "grok", "openai", "langchain", "rule"}:
            return "auto"
        return value

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_mysql(self) -> bool:
        return self.database_url.startswith(("mysql", "mariadb"))

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgresql", "postgres"))

    @property
    def llm_enabled(self) -> bool:
        """True when a real LLM provider is configured and usable."""
        if self.llm_provider == "rule":
            return False
        if self.llm_provider == "grok":
            return bool(self.xai_api_key)
        return bool(self.openai_api_key or self.xai_api_key)

    @property
    def smtp_enabled(self) -> bool:
        return bool(self.smtp_host)

    @property
    def sms_enabled(self) -> bool:
        return bool(self.twilio_account_sid and self.twilio_auth_token and self.twilio_from)

    @property
    def base_url(self) -> str:
        """Absolute site URL without a trailing slash (for links in emails)."""
        if self.site_url:
            return self.site_url.rstrip("/")
        return f"http://{self.host}:{self.port}"

    @property
    def database_label(self) -> str:
        if self.is_sqlite:
            return "sqlite"
        if self.is_mysql:
            return "mysql"
        if self.is_postgres:
            return "postgres"
        return "other"

    def format_money(self, value) -> str:
        """Format an amount with the configured currency symbol, e.g. ``₱1,234.50``."""
        from decimal import Decimal, InvalidOperation

        try:
            amount = Decimal(str(value if value is not None else 0))
        except (InvalidOperation, ValueError):
            amount = Decimal("0")
        sign = "-" if amount < 0 else ""
        return f"{sign}{self.currency_symbol}{abs(amount):,.2f}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
