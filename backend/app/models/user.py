from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from .base import IdMixin, TimestampMixin, user_fk, utcnow


class User(Base, IdMixin, TimestampMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(254), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(300), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    onboarding_step: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan", passive_deletes=True)


class UserSession(Base, IdMixin):
    __tablename__ = "user_sessions"

    user_id: Mapped[str] = user_fk()
    token_digest: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    user_agent: Mapped[str] = mapped_column(String(300), default="", nullable=False)

    user: Mapped[User] = relationship(back_populates="sessions")


class UserSettings(Base, IdMixin, TimestampMixin):
    """Per-user preferences for the agent and sending. Platform provider keys never live here."""

    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    agent_settings_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    daily_email_limit: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    llm_preference: Mapped[str] = mapped_column(String(40), default="auto", nullable=False)
