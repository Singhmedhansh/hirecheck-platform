from __future__ import annotations

from datetime import date

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from .base import IdMixin, TimestampMixin, user_fk

# provenance values: user_entered | resume_extracted | ai_suggested_unconfirmed


class CandidateProfile(Base, IdMixin, TimestampMixin):
    __tablename__ = "candidate_profiles"

    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    preferred_name: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(254), default="", nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    city: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    country: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    headline: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    linkedin_url: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    github_url: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    portfolio_url: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    other_links: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # Job preferences
    target_roles: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    job_types: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # internship/full-time/contract/freelance
    preferred_locations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    work_modes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # remote/hybrid/onsite
    industries: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    experience_level: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # student/entry/mid/senior
    salary_expectation: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    work_authorization: Mapped[str] = mapped_column(String(200), default="", nullable=False)

    educations: Mapped[list["Education"]] = relationship(cascade="all, delete-orphan", passive_deletes=True, order_by="Education.sort_order")
    experiences: Mapped[list["Experience"]] = relationship(cascade="all, delete-orphan", passive_deletes=True, order_by="Experience.sort_order")
    skills: Mapped[list["Skill"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    projects: Mapped[list["Project"]] = relationship(cascade="all, delete-orphan", passive_deletes=True, order_by="Project.sort_order")
    achievements: Mapped[list["Achievement"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class _Fact:
    """Shared columns for every candidate fact: where it came from and whether the user confirmed it."""

    provenance: Mapped[str] = mapped_column(String(40), default="user_entered", nullable=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Education(Base, IdMixin, _Fact):
    __tablename__ = "educations"
    profile_id: Mapped[str] = mapped_column(String(32), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = user_fk()
    institution: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    degree: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    field_of_study: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    start_year: Mapped[int | None] = mapped_column(Integer)
    end_year: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # studying/graduated
    grade: Mapped[str] = mapped_column(String(40), default="", nullable=False)


class Experience(Base, IdMixin, _Fact):
    __tablename__ = "experiences"
    profile_id: Mapped[str] = mapped_column(String(32), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = user_fk()
    organisation: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    role: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    kind: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # internship/job/volunteer/freelance
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    bullets: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class Skill(Base, IdMixin, _Fact):
    __tablename__ = "skills"
    profile_id: Mapped[str] = mapped_column(String(32), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = user_fk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # language/framework/tool/soft
    level: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # beginner/intermediate/advanced
    evidence: Mapped[str] = mapped_column(String(400), default="", nullable=False)

    __table_args__ = (Index("ix_skills_profile_name", "profile_id", "name"),)


class Project(Base, IdMixin, _Fact):
    __tablename__ = "projects"
    profile_id: Mapped[str] = mapped_column(String(32), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = user_fk()
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    technologies: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    contribution: Mapped[str] = mapped_column(Text, default="", nullable=False)
    url: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    bullets: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class Achievement(Base, IdMixin, _Fact):
    __tablename__ = "achievements"
    profile_id: Mapped[str] = mapped_column(String(32), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = user_fk()
    kind: Mapped[str] = mapped_column(String(40), default="achievement", nullable=False)  # certification/achievement/award
    title: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    issuer: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    year: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[str] = mapped_column(String(500), default="", nullable=False)


class ProfileImportDraft(Base, IdMixin, TimestampMixin):
    """A parsed resume waiting for the user's review. Never overwrites the confirmed profile on its own."""

    __tablename__ = "profile_import_drafts"
    user_id: Mapped[str] = user_fk()
    file_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("uploaded_files.id", ondelete="SET NULL"))
    extracted: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    method: Mapped[str] = mapped_column(String(40), default="deterministic", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)  # pending/applied/discarded
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
