"""Platform configuration.

All provider keys here are PLATFORM-level (the HireCheck operator's). End users never supply
AI or search keys. Every provider key is optional: the app starts and works with all of them blank.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


def normalise_db_url(url: str) -> str:
    """Hosts hand out `postgres://` or `postgresql://` URLs; SQLAlchemy needs to be told to use the psycopg 3 driver."""
    url = (url or "").strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def split_keys(raw: str) -> list[str]:
    """Split a setting that may hold one key or several (comma, space or newline separated); drop blanks and duplicates."""
    parts = [p.strip().strip("\"'") for p in re.split(r"[,\s]+", raw or "")]
    return list(dict.fromkeys(p for p in parts if p))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR.parent / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- core ---
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    frontend_origin: str = "http://127.0.0.1:3000"
    app_secret_key: str = "dev-only-change-me"
    # Fernet key (urlsafe base64, 32 bytes). Generated and persisted locally if blank in development.
    app_encryption_key: str = ""
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'hirecheck.db').as_posix()}"
    upload_dir: str = str(BACKEND_DIR / "storage" / "uploads")
    generated_dir: str = str(BACKEND_DIR / "storage" / "generated")
    temp_dir: str = str(BACKEND_DIR / "storage" / "temp")
    max_upload_mb: int = 12
    session_days: int = 14
    cookie_secure: bool = False
    # Run the background worker inside the API process instead of `python -m app.worker`.
    # For single-instance hosts only; keep false locally and use the separate worker.
    run_worker_in_process: bool = False

    # --- LLM providers (platform keys; all optional) ---
    llm_provider_order: str = "ollama,gemini,groq,openrouter"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    gemini_api_key: str = ""
    gemini_model: str = ""
    groq_api_key: str = ""
    groq_model: str = ""
    openrouter_api_key: str = ""
    openrouter_model: str = ""
    llm_timeout_seconds: float = 30.0
    # Platform-wide switch. A user must ALSO grant per-category consent before profile data goes to a cloud model.
    allow_cloud_ai_for_personal_data: bool = False

    # --- search providers (platform keys; optional) ---
    # Tavily and Brave are used first when keyed; "gemini" (Google Search grounding through the Gemini key) is the fallback.
    search_provider_order: str = "tavily,brave,gemini"
    gemini_search_model: str = ""  # defaults to GEMINI_MODEL
    tavily_api_key: str = ""
    brave_search_api_key: str = ""
    search_cache_seconds: int = 900

    # --- Google OAuth (Gmail connect, per user) ---
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://127.0.0.1:3000/api/v1/outreach/google/callback"

    # --- platform email (Resend; optional) ---
    # Lets named accounts send approved applications without connecting a mailbox. It sends from the operator's own
    # domain, so it stays off for everyone who is not listed: an open sign-up must never become an open mail relay.
    resend_api_key: str = ""
    resend_from: str = ""  # an address on a domain verified in Resend
    resend_allowed_users: str = ""  # comma-separated account emails
    resend_daily_cap: int = 10  # across all accounts

    # --- hosting ---
    # Free hosts sleep when idle, which wipes a SQLite file. Until this ISO time the app requests its own public URL.
    keep_awake_until: str = ""
    render_external_url: str = ""

    # --- limits ---
    max_agent_opportunities: int = 10
    max_emails_per_day: int = 5
    require_approval_to_send: bool = True
    require_approval_to_submit: bool = True
    verify_rate_per_minute: int = 20

    # --- fetch safety ---
    fetch_timeout_seconds: float = 10.0
    fetch_max_bytes: int = 1_500_000
    fetch_max_redirects: int = 4

    @field_validator("database_url", mode="before")
    @classmethod
    def _db_url(cls, v):
        return normalise_db_url(v) if isinstance(v, str) else v

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"

    # A provider key setting may hold several keys separated by commas, spaces or newlines. They are
    # tried in rotation, and a key that is rejected or rate limited is skipped for a while.
    @property
    def gemini_keys(self) -> list[str]:
        return split_keys(self.gemini_api_key)

    @property
    def groq_keys(self) -> list[str]:
        return split_keys(self.groq_api_key)

    @property
    def openrouter_keys(self) -> list[str]:
        return split_keys(self.openrouter_api_key)

    @property
    def llm_order(self) -> list[str]:
        return [p.strip() for p in self.llm_provider_order.split(",") if p.strip()]

    @property
    def search_order(self) -> list[str]:
        return [p.strip() for p in self.search_provider_order.split(",") if p.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
