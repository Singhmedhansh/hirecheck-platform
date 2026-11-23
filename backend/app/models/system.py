from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from .base import IdMixin, TimestampMixin, user_fk, utcnow


class ProviderConnection(Base, IdMixin, TimestampMixin):
    """A user's own connection (Gmail OAuth, SMTP app password, employer ATS credentials).

    Platform AI/search keys are NOT stored here; they live in server configuration.
    `encrypted_secret` is never returned by any API response.
    """

    __tablename__ = "provider_connections"

    user_id: Mapped[str] = user_fk()
    provider: Mapped[str] = mapped_column(String(30), nullable=False)  # gmail/smtp/greenhouse/lever
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    account_label: Mapped[str] = mapped_column(String(254), default="", nullable=False)
    encrypted_secret: Mapped[str] = mapped_column(Text, default="", nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="connected", nullable=False)

    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_conn_user_provider"),)


class OAuthState(Base, IdMixin):
    __tablename__ = "oauth_states"

    user_id: Mapped[str] = user_fk()
    state_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    code_verifier: Mapped[str] = mapped_column(String(200), nullable=False)
    purpose: Mapped[str] = mapped_column(String(30), default="gmail", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ConsentRecord(Base, IdMixin):
    __tablename__ = "consent_records"

    user_id: Mapped[str] = user_fk()
    provider: Mapped[str] = mapped_column(String(40), nullable=False)  # cloud_ai
    data_category: Mapped[str] = mapped_column(String(40), nullable=False)  # profile/resume/job_text
    purpose: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_consent_user_cat", "user_id", "data_category"),)


class AuditEvent(Base, IdMixin):
    __tablename__ = "audit_events"

    user_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    entity_id: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class DiscoverySource(Base, IdMixin):
    """An employer job board the user wants HireCheck to read (public Greenhouse board token / Lever site)."""

    __tablename__ = "discovery_sources"

    user_id: Mapped[str] = user_fk()
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # greenhouse/lever
    token: Mapped[str] = mapped_column(String(120), nullable=False)
    label: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("user_id", "kind", "token", name="uq_source_user_kind_token"),)


class ProviderEvent(Base, IdMixin):
    """Operational log of provider calls and fallbacks. Never stores prompts or personal data."""

    __tablename__ = "provider_events"

    user_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # llm/search/email/ats
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    task: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    outcome: Mapped[str] = mapped_column(String(30), nullable=False)  # ok/skipped/error/fallback
    detail: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class SearchCache(Base):
    """Short-lived cache of identical search requests (global, contains no personal data)."""

    __tablename__ = "search_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    response: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
