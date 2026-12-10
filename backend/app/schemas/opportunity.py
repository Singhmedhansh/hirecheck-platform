from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from .common import ORM


class OpportunityText(BaseModel):
    text: str = Field(..., min_length=20, max_length=40000)
    source_note: str = Field("", max_length=300)


class OpportunityManual(BaseModel):
    company: str = Field("", max_length=200)
    role: str = Field("", max_length=240)
    location: str = Field("", max_length=200)
    employment_type: str = Field("unknown", max_length=40)
    work_mode: str = Field("unknown", max_length=20)
    salary_text: str = Field("", max_length=160)
    description: str = Field("", max_length=40000)
    application_url: str = Field("", max_length=1000)
    recruiter_email: str = Field("", max_length=254)
    company_domain: str = Field("", max_length=253)


class OpportunityUrl(BaseModel):
    url: str = Field(..., min_length=4, max_length=2000)


class OpportunityUpdate(BaseModel):
    company: str | None = Field(None, max_length=200)
    role: str | None = Field(None, max_length=240)
    location: str | None = Field(None, max_length=200)
    employment_type: str | None = Field(None, max_length=40)
    work_mode: str | None = Field(None, max_length=20)
    salary_text: str | None = Field(None, max_length=160)
    deadline: str | None = Field(None, max_length=60)
    description: str | None = Field(None, max_length=40000)
    application_url: str | None = Field(None, max_length=1000)
    recruiter_name: str | None = Field(None, max_length=160)
    recruiter_email: str | None = Field(None, max_length=254)
    company_domain: str | None = Field(None, max_length=253)
    required_skills: list[str] | None = None
    preferred_skills: list[str] | None = None


class VerdictSummary(BaseModel):
    id: str
    score: float | None
    verdict: str
    coverage_done: int
    coverage_total: int
    risk_level: str
    risk_score: int = 0
    coverage_pct: int = 0
    availability: str = "unknown"
    explanation: str = ""
    checked_at: datetime


class OpportunityOut(ORM):
    id: str
    company: str
    role: str
    employment_type: str
    location: str
    work_mode: str
    salary_text: str
    deadline: str
    description: str
    source_type: str
    source_url: str
    application_url: str
    ats: str
    ats_board: str
    recruiter_name: str
    recruiter_email: str
    company_domain: str
    required_skills: list[str]
    preferred_skills: list[str]
    is_demo: bool
    reviewed: bool
    last_checked_at: datetime | None
    created_at: datetime
    extraction_method: str = ""
    extraction_spans: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    latest: VerdictSummary | None = None
    match_score: float | None = None


class CheckOut(BaseModel):
    code: str
    label: str
    weight: int
    status: str
    detail: str


class FlagOut(ORM):
    rule_code: str
    severity: str
    matched_text: str
    explanation: str
    heuristic: bool


class EvidenceOut(ORM):
    id: str
    check_code: str
    source_url: str
    source_domain: str
    title: str
    source_type: str
    tier: int
    excerpt: str
    finding: str
    supports: bool | None
    fetch_status: str
    retrieved_at: datetime


class VerificationOut(BaseModel):
    id: str
    opportunity_id: str
    score: float | None
    verdict: str
    coverage_done: int
    coverage_total: int
    risk_level: str
    risk_score: int = 0
    coverage_pct: int = 0
    availability: str = "unknown"
    explanation: str = ""
    severe_override: bool
    checks: list[CheckOut]
    flags: list[FlagOut]
    evidence: list[EvidenceOut]
    recommendations: list[str]
    providers_used: dict
    ai_review: dict | None = None
    checked_at: datetime
    automation_blocked: str | None = None
    disclaimer: str = (
        "This is an evidence-support score, not a probability that the job is genuine or fake. "
        "Unknown means a check could not be completed, not that the job is fake."
    )
