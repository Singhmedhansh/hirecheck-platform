from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class _Fact(BaseModel):
    id: str | None = None
    provenance: str = "user_entered"
    confirmed: bool = True


class EducationIn(_Fact):
    institution: str = Field("", max_length=200)
    degree: str = Field("", max_length=160)
    field_of_study: str = Field("", max_length=160)
    start_year: int | None = Field(None, ge=1950, le=2100)
    end_year: int | None = Field(None, ge=1950, le=2100)
    status: str = Field("", max_length=40)
    grade: str = Field("", max_length=40)


class ExperienceIn(_Fact):
    organisation: str = Field("", max_length=200)
    role: str = Field("", max_length=160)
    kind: str = Field("", max_length=40)
    start_date: date | None = None
    end_date: date | None = None
    current: bool = False
    description: str = Field("", max_length=4000)
    bullets: list[str] = Field(default_factory=list, max_length=20)


class SkillIn(_Fact):
    name: str = Field(..., min_length=1, max_length=100)
    category: str = Field("", max_length=40)
    level: str = Field("", max_length=40)
    evidence: str = Field("", max_length=400)


class ProjectIn(_Fact):
    name: str = Field("", max_length=200)
    description: str = Field("", max_length=4000)
    technologies: list[str] = Field(default_factory=list, max_length=30)
    contribution: str = Field("", max_length=2000)
    url: str = Field("", max_length=300)
    bullets: list[str] = Field(default_factory=list, max_length=20)


class AchievementIn(_Fact):
    kind: str = Field("achievement", max_length=40)
    title: str = Field("", max_length=240)
    issuer: str = Field("", max_length=200)
    year: int | None = Field(None, ge=1950, le=2100)
    detail: str = Field("", max_length=500)


class ProfilePayload(BaseModel):
    full_name: str = Field("", max_length=160)
    preferred_name: str = Field("", max_length=80)
    email: str = Field("", max_length=254)
    phone: str = Field("", max_length=40)
    city: str = Field("", max_length=120)
    country: str = Field("", max_length=80)
    headline: str = Field("", max_length=200)
    summary: str = Field("", max_length=3000)
    linkedin_url: str = Field("", max_length=300)
    github_url: str = Field("", max_length=300)
    portfolio_url: str = Field("", max_length=300)
    other_links: list[str] = Field(default_factory=list, max_length=10)
    target_roles: list[str] = Field(default_factory=list, max_length=15)
    job_types: list[str] = Field(default_factory=list, max_length=6)
    preferred_locations: list[str] = Field(default_factory=list, max_length=15)
    work_modes: list[str] = Field(default_factory=list, max_length=3)
    industries: list[str] = Field(default_factory=list, max_length=15)
    experience_level: str = Field("", max_length=40)
    salary_expectation: str = Field("", max_length=120)
    work_authorization: str = Field("", max_length=200)
    educations: list[EducationIn] = Field(default_factory=list, max_length=12)
    experiences: list[ExperienceIn] = Field(default_factory=list, max_length=30)
    skills: list[SkillIn] = Field(default_factory=list, max_length=80)
    projects: list[ProjectIn] = Field(default_factory=list, max_length=30)
    achievements: list[AchievementIn] = Field(default_factory=list, max_length=40)


class ProfileOut(ProfilePayload):
    id: str
    completeness: int = 0
    missing: list[str] = Field(default_factory=list)


class ImportDraftOut(BaseModel):
    id: str
    status: str
    method: str
    warnings: list[str]
    extracted: ProfilePayload
    degraded_reason: str = ""


class ConsentIn(BaseModel):
    category: str = Field(..., pattern="^(profile|resume|job_text)$")
    granted: bool


class OnboardingIn(BaseModel):
    step: int = Field(..., ge=0, le=7)
