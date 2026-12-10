from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from .base import IdMixin, TimestampMixin, user_fk, utcnow


class Opportunity(Base, IdMixin, TimestampMixin):
    __tablename__ = "opportunities"

    user_id: Mapped[str] = user_fk()
    company: Mapped[str] = mapped_column(String(200), default="", nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(240), default="", nullable=False, index=True)
    employment_type: Mapped[str] = mapped_column(String(40), default="unknown", nullable=False)
    location: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    work_mode: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    salary_text: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    deadline: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    application_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    ats: Mapped[str] = mapped_column(String(30), default="", nullable=False)  # greenhouse/lever/""
    ats_board: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    external_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    recruiter_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    recruiter_email: Mapped[str] = mapped_column(String(254), default="", nullable=False)
    company_domain: Mapped[str] = mapped_column(String(253), default="", nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    extracted: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # incl. evidence spans
    required_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # user confirmed extracted fields
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    verifications: Mapped[list["VerificationRun"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="VerificationRun.checked_at.desc()"
    )

    __table_args__ = (Index("ix_opp_user_canonical", "user_id", "canonical_url"),)


class VerificationRun(Base, IdMixin):
    __tablename__ = "verification_runs"

    user_id: Mapped[str] = user_fk()
    opportunity_id: Mapped[str] = mapped_column(String(32), ForeignKey("opportunities.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="completed", nullable=False)
    score: Mapped[float | None] = mapped_column(Float)  # null when evidence is insufficient
    verdict: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    coverage_done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    coverage_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), default="none", nullable=False)  # none/low/medium/high/severe
    severe_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    risk_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0-100, separate from credibility
    coverage_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    availability: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)  # available/expired/unknown
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    checks: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    recommendations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    providers_used: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ai_review: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # AI second opinion; null when none was requested
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    evidence: Mapped[list["EvidenceItem"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    flags: Mapped[list["RiskFlag"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class EvidenceItem(Base, IdMixin):
    __tablename__ = "evidence_items"

    user_id: Mapped[str] = user_fk()
    verification_id: Mapped[str] = mapped_column(String(32), ForeignKey("verification_runs.id", ondelete="CASCADE"), index=True, nullable=False)
    check_code: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    source_domain: Mapped[str] = mapped_column(String(253), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # official_career_page/ats_board/dns/rdap/search_snippet/user_text
    tier: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    finding: Mapped[str] = mapped_column(Text, default="", nullable=False)
    supports: Mapped[bool | None] = mapped_column(Boolean)  # True supports claim, False contradicts, None neutral
    fetch_status: Mapped[str] = mapped_column(String(40), default="ok", nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RiskFlag(Base, IdMixin):
    __tablename__ = "risk_flags"

    user_id: Mapped[str] = user_fk()
    verification_id: Mapped[str] = mapped_column(String(32), ForeignKey("verification_runs.id", ondelete="CASCADE"), index=True, nullable=False)
    rule_code: Mapped[str] = mapped_column(String(60), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # info/low/medium/high/severe
    matched_text: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    heuristic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)  # unverified heuristic signal


class MatchRun(Base, IdMixin):
    __tablename__ = "match_runs"

    user_id: Mapped[str] = user_fk()
    opportunity_id: Mapped[str] = mapped_column(String(32), ForeignKey("opportunities.id", ondelete="CASCADE"), index=True, nullable=False)
    profile_id: Mapped[str] = mapped_column(String(32), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    breakdown: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    unknowns: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    skill_gap: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    eligibility_questions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
