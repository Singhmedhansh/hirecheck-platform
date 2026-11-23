from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

EmploymentType = Literal["internship", "full-time", "part-time", "contract", "freelance", "unknown"]
WorkMode = Literal["remote", "hybrid", "onsite", "unknown"]
PaymentRequest = Literal["none", "official_portal", "personal_account", "unspecified", "unknown"]


class ExtractedOpportunity(BaseModel):
    """Everything here is extracted, never invented. Unknown values stay None / [] / 'unknown'."""

    company_name: str | None = None
    role_title: str | None = None
    employment_type: EmploymentType = "unknown"
    location: str | None = None
    work_mode: WorkMode = "unknown"
    salary_or_stipend: str | None = None
    application_deadline: str | None = None
    job_description: str = ""
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    recruiter_name: str | None = None
    recruiter_email: str | None = None
    company_domain: str | None = None
    application_url: str | None = None
    payment_request: PaymentRequest = "unknown"
    payment_amounts: list[int] = Field(default_factory=list)
    sensitive_information_request: list[str] = Field(default_factory=list)
    selection_claims: list[str] = Field(default_factory=list)
    mentions_selection_process: bool = False
    links: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    source_type: str = "user_submitted"
    method: str = "deterministic"
    # field name -> the short text span it was taken from
    spans: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class LLMExtraction(BaseModel):
    """The subset a language model is asked to fill. Merged under deterministic results, never over them."""

    company_name: str | None = None
    role_title: str | None = None
    employment_type: EmploymentType = "unknown"
    location: str | None = None
    work_mode: WorkMode = "unknown"
    salary_or_stipend: str | None = None
    application_deadline: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    recruiter_name: str | None = None
