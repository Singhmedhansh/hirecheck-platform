"""Profile persistence: upsert-by-id (so resume provenance stays valid), serialisation, completeness, confirmed facts."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..models import Achievement, CandidateProfile, ConsentRecord, Education, Experience, Project, Skill, User
from ..models.base import utcnow
from ..schemas.profile import ProfileOut, ProfilePayload
from .matching.skills import normalise_skill

_SCALARS = [
    "full_name", "preferred_name", "email", "phone", "city", "country", "headline", "summary", "linkedin_url", "github_url",
    "portfolio_url", "other_links", "target_roles", "job_types", "preferred_locations", "work_modes", "industries",
    "experience_level", "salary_expectation", "work_authorization",
]
_CHILDREN = [
    ("educations", Education, ["institution", "degree", "field_of_study", "start_year", "end_year", "status", "grade"]),
    ("experiences", Experience, ["organisation", "role", "kind", "start_date", "end_date", "current", "description", "bullets"]),
    ("skills", Skill, ["name", "category", "level", "evidence"]),
    ("projects", Project, ["name", "description", "technologies", "contribution", "url", "bullets"]),
    ("achievements", Achievement, ["kind", "title", "issuer", "year", "detail"]),
]


def get_or_create_profile(db: Session, user: User) -> CandidateProfile:
    p = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    if p is None:
        p = CandidateProfile(user_id=user.id, full_name=user.name, email=user.email)
        db.add(p)
        db.flush()
    return p


def apply_payload(db: Session, user: User, profile: CandidateProfile, payload: ProfilePayload) -> None:
    for f in _SCALARS:
        setattr(profile, f, getattr(payload, f))
    for attr, model, fields in _CHILDREN:
        existing = {c.id: c for c in getattr(profile, attr)}
        keep: set[str] = set()
        for order, item in enumerate(getattr(payload, attr)):
            row = existing.get(item.id) if item.id else None
            if row is None:
                row = model(profile_id=profile.id, user_id=user.id)
                db.add(row)
            for f in fields:
                v = getattr(item, f)
                if attr == "skills" and f == "name":
                    v = normalise_skill(v)
                setattr(row, f, v)
            row.provenance, row.confirmed, row.sort_order = item.provenance, item.confirmed, order
            db.flush()
            keep.add(row.id)
        for cid, row in existing.items():
            if cid not in keep:
                db.delete(row)
    db.flush()
    db.refresh(profile)


def _dump(rows, fields: list[str]) -> list[dict]:
    return [{"id": r.id, "provenance": r.provenance, "confirmed": r.confirmed, **{f: getattr(r, f) for f in fields}} for r in rows]


def completeness(profile: CandidateProfile) -> tuple[int, list[str]]:
    checks = {
        "Full name": bool(profile.full_name),
        "Contact email": bool(profile.email),
        "Location": bool(profile.city),
        "Education": bool(profile.educations),
        "Skills": len(profile.skills) >= 3,
        "Projects or experience": bool(profile.projects or profile.experiences),
        "Target roles": bool(profile.target_roles),
        "Job types": bool(profile.job_types),
        "Links (GitHub, LinkedIn or portfolio)": bool(profile.github_url or profile.linkedin_url or profile.portfolio_url),
    }
    missing = [k for k, v in checks.items() if not v]
    return round(100 * (len(checks) - len(missing)) / len(checks)), missing


def serialize(profile: CandidateProfile) -> ProfileOut:
    pct, missing = completeness(profile)
    data = {f: getattr(profile, f) for f in _SCALARS}
    for attr, _model, fields in _CHILDREN:
        data[attr] = _dump(getattr(profile, attr), fields)
    return ProfileOut(id=profile.id, completeness=pct, missing=missing, **data)


# ---------- confirmed facts (the only content resumes and emails may use) ----------
def confirmed_facts(profile: CandidateProfile) -> dict:
    """Snapshot of confirmed facts with ids, for generation and provenance checks."""
    return {
        "profile": {k: getattr(profile, k) for k in ("full_name", "email", "phone", "city", "country", "linkedin_url", "github_url", "portfolio_url", "headline", "summary")},
        "educations": [r for r in _dump([e for e in profile.educations if e.confirmed], _CHILDREN[0][2])],
        "experiences": [r for r in _dump([e for e in profile.experiences if e.confirmed], _CHILDREN[1][2])],
        "skills": [r for r in _dump([e for e in profile.skills if e.confirmed], _CHILDREN[2][2])],
        "projects": [r for r in _dump([e for e in profile.projects if e.confirmed], _CHILDREN[3][2])],
        "achievements": [r for r in _dump([e for e in profile.achievements if e.confirmed], _CHILDREN[4][2])],
    }


def unconfirmed_count(profile: CandidateProfile) -> int:
    return sum(1 for attr, *_ in _CHILDREN for r in getattr(profile, attr) if not r.confirmed)


# ---------- consent ----------
def has_cloud_consent(db: Session, user: User, category: str) -> bool:
    row = db.scalar(
        select(ConsentRecord).where(ConsentRecord.user_id == user.id, ConsentRecord.data_category == category).order_by(ConsentRecord.granted_at.desc()).limit(1)
    )
    return bool(row and row.revoked_at is None)


def cloud_allowed(db: Session, user: User, category: str) -> bool:
    """Personal data may reach a cloud model only if the platform permits it AND this user granted that category."""
    return get_settings().allow_cloud_ai_for_personal_data and has_cloud_consent(db, user, category)


def set_consent(db: Session, user: User, category: str, granted: bool) -> None:
    current = db.scalars(
        select(ConsentRecord).where(ConsentRecord.user_id == user.id, ConsentRecord.data_category == category, ConsentRecord.revoked_at.is_(None))
    ).all()
    if granted:
        if not current:
            db.add(ConsentRecord(user_id=user.id, provider="cloud_ai", data_category=category, purpose="Let HireCheck's AI providers process this data to extract and write content."))
    else:
        for c in current:
            c.revoked_at = utcnow()
