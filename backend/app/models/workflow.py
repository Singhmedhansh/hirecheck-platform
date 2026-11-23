from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from .base import IdMixin, TimestampMixin, user_fk, utcnow


class UploadedFile(Base, IdMixin):
    __tablename__ = "uploaded_files"

    user_id: Mapped[str] = user_fk()
    kind: Mapped[str] = mapped_column(String(30), default="document", nullable=False)  # resume/job_document/image
    original_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    stored_path: Mapped[str] = mapped_column(String(300), nullable=False)  # relative to upload dir
    mime_type: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ResumeVersion(Base, IdMixin):
    __tablename__ = "resume_versions"

    user_id: Mapped[str] = user_fk()
    opportunity_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("opportunities.id", ondelete="SET NULL"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    template: Mapped[str] = mapped_column(String(40), default="classic", nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    content: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source_facts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    generated_by: Mapped[str] = mapped_column(String(40), default="template", nullable=False)
    factual_reviewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    docx_path: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    pdf_path: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class CoverLetter(Base, IdMixin):
    __tablename__ = "cover_letters"

    user_id: Mapped[str] = user_fk()
    opportunity_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("opportunities.id", ondelete="SET NULL"), index=True)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    generated_by: Mapped[str] = mapped_column(String(40), default="template", nullable=False)
    docx_path: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    pdf_path: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EmailDraft(Base, IdMixin, TimestampMixin):
    __tablename__ = "email_drafts"

    user_id: Mapped[str] = user_fk()
    opportunity_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("opportunities.id", ondelete="SET NULL"), index=True)
    recipient: Mapped[str] = mapped_column(String(254), default="", nullable=False)
    recipient_source: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    subject: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tone: Mapped[str] = mapped_column(String(20), default="professional", nullable=False)
    attachments: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # [{type, id}]
    # DRAFT | MAILTO_OPENED | APPROVED | SENDING | SENT | FAILED | SEND_STATUS_UNKNOWN | CANCELLED
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    provider_message_id: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    generated_by: Mapped[str] = mapped_column(String(40), default="template", nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Application(Base, IdMixin, TimestampMixin):
    __tablename__ = "applications"

    user_id: Mapped[str] = user_fk()
    opportunity_id: Mapped[str] = mapped_column(String(32), ForeignKey("opportunities.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="DISCOVERED", nullable=False, index=True)
    submission_mode: Mapped[str] = mapped_column(String(20), default="", nullable=False)  # api/handoff/manual
    external_id: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    provider_response: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    official_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    resume_version_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("resume_versions.id", ondelete="SET NULL"))
    cover_letter_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("cover_letters.id", ondelete="SET NULL"))
    email_draft_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("email_drafts.id", ondelete="SET NULL"))
    credibility_score: Mapped[float | None] = mapped_column(Float)
    credibility_verdict: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    match_score: Mapped[float | None] = mapped_column(Float)
    answers: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # application answer packet
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    followup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    __table_args__ = (UniqueConstraint("user_id", "opportunity_id", name="uq_application_user_opp"),)


class ApplicationEvent(Base, IdMixin):
    __tablename__ = "application_events"

    user_id: Mapped[str] = user_fk()
    application_id: Mapped[str] = mapped_column(String(32), ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    actor: Mapped[str] = mapped_column(String(20), default="user", nullable=False)  # user/agent/system
    event: Mapped[str] = mapped_column(String(60), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgentRun(Base, IdMixin, TimestampMixin):
    __tablename__ = "agent_runs"

    user_id: Mapped[str] = user_fk()
    # PENDING RUNNING NEEDS_USER_INPUT AWAITING_APPROVAL COMPLETED PARTIAL FAILED CANCELLED
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False, index=True)
    settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stage: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentRunItem(Base, IdMixin, TimestampMixin):
    __tablename__ = "agent_run_items"

    user_id: Mapped[str] = user_fk()
    run_id: Mapped[str] = mapped_column(String(32), ForeignKey("agent_runs.id", ondelete="CASCADE"), index=True, nullable=False)
    opportunity_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("opportunities.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    # discovered | verified | excluded_risk | excluded_low_match | prepared | awaiting_approval | failed
    outcome: Mapped[str] = mapped_column(String(30), default="discovered", nullable=False)
    steps: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # [{step,status,detail,at}]
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ApprovalItem(Base, IdMixin, TimestampMixin):
    __tablename__ = "approval_items"

    user_id: Mapped[str] = user_fk()
    # SEND_EMAIL | SUBMIT_APPLICATION | OPEN_HANDOFF
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    # PENDING | APPROVED | REJECTED | EXECUTED | FAILED
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # exact action details shown to the user
    agent_run_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("agent_runs.id", ondelete="SET NULL"))
    opportunity_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("opportunities.id", ondelete="CASCADE"))
    application_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("applications.id", ondelete="CASCADE"))
    email_draft_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("email_drafts.id", ondelete="CASCADE"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class BackgroundTask(Base, IdMixin):
    __tablename__ = "background_tasks"

    user_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    task_type: Mapped[str] = mapped_column(String(60), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)  # queued/running/done/failed/interrupted/cancelled
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    locked_by: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_tasks_status_run_after", "status", "run_after"),)
