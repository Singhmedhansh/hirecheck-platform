"""Opportunity persistence helpers and the verification runner."""
from __future__ import annotations

import hashlib
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import EvidenceItem, MatchRun, Opportunity, RiskFlag, User, VerificationRun
from ..models.base import utcnow
from ..schemas.extraction import ExtractedOpportunity
from ..schemas.opportunity import CheckOut, EvidenceOut, FlagOut, OpportunityOut, VerdictSummary, VerificationOut
from .container import verify_deps
from .intake.extract import extract_deterministic
from .verification.domain import host_of, registrable
from .verification.engine import OpportunityInput, VerificationReport, automation_blocked, verify_opportunity
from ..providers.search.base import canonical_url


def dedupe_key(company: str, role: str, url: str) -> str:
    base = canonical_url(url) if url else f"{company.lower().strip()}|{role.lower().strip()}"
    return hashlib.sha1(base.encode()).hexdigest()


def find_duplicate(db: Session, user: User, *, canonical: str, external_id: str = "", ats_board: str = "") -> Opportunity | None:
    if canonical:
        hit = db.scalar(select(Opportunity).where(Opportunity.user_id == user.id, Opportunity.canonical_url == canonical).limit(1))
        if hit:
            return hit
    if external_id and ats_board:
        return db.scalar(select(Opportunity).where(Opportunity.user_id == user.id, Opportunity.external_id == external_id, Opportunity.ats_board == ats_board).limit(1))
    return None


def create_from_extraction(db: Session, user: User, ex: ExtractedOpportunity, *, raw_text: str, source_url: str = "", source_type: str = "user_text", **extra) -> Opportunity:
    opp = Opportunity(
        user_id=user.id,
        company=ex.company_name or "",
        role=ex.role_title or "",
        employment_type=ex.employment_type,
        location=ex.location or "",
        work_mode=ex.work_mode,
        salary_text=ex.salary_or_stipend or "",
        deadline=ex.application_deadline or "",
        description=ex.job_description,
        source_type=source_type,
        source_url=source_url,
        canonical_url=canonical_url(source_url) if source_url else "",
        application_url=ex.application_url or "",
        recruiter_name=ex.recruiter_name or "",
        recruiter_email=ex.recruiter_email or "",
        company_domain=ex.company_domain or "",
        raw_text=raw_text[:40000],
        extracted=ex.model_dump(mode="json"),
        required_skills=ex.required_skills,
        preferred_skills=ex.preferred_skills,
        **extra,
    )
    db.add(opp)
    db.flush()
    return opp


def to_input(o: Opportunity) -> OpportunityInput:
    ex = o.extracted or {}
    return OpportunityInput(
        company=o.company, role=o.role, location=o.location, employment_type=o.employment_type, description=o.description, raw_text=o.raw_text or o.description,
        recruiter_email=o.recruiter_email, company_domain=o.company_domain, application_url=o.application_url, source_url=o.source_url,
        ats=o.ats, ats_board=o.ats_board, external_id=o.external_id, payment_amounts=list(ex.get("payment_amounts") or []),
        mentions_selection_process=bool(ex.get("mentions_selection_process")), source_type=o.source_type,
    )


def refresh_derived_fields(o: Opportunity) -> None:
    """After the user edits fields, keep derived data consistent without re-running a model."""
    if o.recruiter_email and not o.company_domain:
        d = o.recruiter_email.rsplit("@", 1)[-1].lower()
        from ..rules.risk_rules import FREE_MAIL_DOMAINS

        if d not in FREE_MAIL_DOMAINS:
            o.company_domain = d
    if o.company_domain:
        o.company_domain = registrable(host_of(o.company_domain)) or o.company_domain
    ex = dict(o.extracted or {})
    ex.update({"company_name": o.company, "role_title": o.role})
    o.extracted = ex


async def run_verification(db: Session, user: User, opp: Opportunity) -> VerificationRun:
    deps = verify_deps(user.id)
    report: VerificationReport = await verify_opportunity(to_input(opp), deps)
    run = VerificationRun(
        user_id=user.id, opportunity_id=opp.id, score=report.score, verdict=report.verdict, coverage_done=report.coverage_done,
        coverage_total=report.coverage_total, risk_level=report.risk_level, severe_override=report.severe_override,
        checks=[c.to_dict() for c in report.checks], recommendations=report.recommendations, providers_used=report.providers_used,
        ai_review=report.ai_review, risk_score=report.risk_score, coverage_pct=report.coverage_pct,
        availability=report.availability, explanation=report.explanation,
    )
    db.add(run)
    db.flush()
    for e in report.evidence:
        db.add(EvidenceItem(
            user_id=user.id, verification_id=run.id, check_code=e.check_code, source_url=e.source_url[:1000], source_domain=registrable(host_of(e.source_url)) if e.source_url else "",
            title=e.title[:300], source_type=e.source_type, tier=e.tier, excerpt=e.excerpt[:1500], finding=e.finding[:1500], supports=e.supports, fetch_status=e.fetch_status,
        ))
    for f in report.flags:
        db.add(RiskFlag(user_id=user.id, verification_id=run.id, rule_code=f.rule_code, severity=f.severity, matched_text=f.matched_text[:400], explanation=f.explanation, heuristic=f.heuristic))
    opp.last_checked_at = utcnow()
    db.commit()
    return run


def latest_run(db: Session, opp_id: str) -> VerificationRun | None:
    return db.scalar(select(VerificationRun).where(VerificationRun.opportunity_id == opp_id).order_by(VerificationRun.checked_at.desc()).limit(1))


def latest_match(db: Session, opp_id: str, user_id: str) -> MatchRun | None:
    return db.scalar(select(MatchRun).where(MatchRun.opportunity_id == opp_id, MatchRun.user_id == user_id).order_by(MatchRun.created_at.desc()).limit(1))


def opportunity_out(db: Session, o: Opportunity) -> OpportunityOut:
    run = latest_run(db, o.id)
    m = latest_match(db, o.id, o.user_id)
    ex = o.extracted or {}
    out = OpportunityOut.model_validate(o)
    out.extraction_method = ex.get("method", "")
    out.extraction_spans = ex.get("spans", {})
    out.warnings = ex.get("warnings", [])
    if run:
        out.latest = VerdictSummary(id=run.id, score=run.score, verdict=run.verdict, coverage_done=run.coverage_done, coverage_total=run.coverage_total, risk_level=run.risk_level, risk_score=run.risk_score, coverage_pct=run.coverage_pct, availability=run.availability, explanation=run.explanation, checked_at=run.checked_at)
    out.match_score = m.score if m else None
    return out


def verification_out(db: Session, run: VerificationRun, *, min_score: float = 0, min_cov: float = 0) -> VerificationOut:
    ev = db.scalars(select(EvidenceItem).where(EvidenceItem.verification_id == run.id).order_by(EvidenceItem.tier, EvidenceItem.retrieved_at)).all()
    fl = db.scalars(select(RiskFlag).where(RiskFlag.verification_id == run.id)).all()
    return VerificationOut(
        id=run.id, opportunity_id=run.opportunity_id, score=run.score, verdict=run.verdict, coverage_done=run.coverage_done, coverage_total=run.coverage_total,
        risk_level=run.risk_level, risk_score=run.risk_score, coverage_pct=run.coverage_pct, availability=run.availability, explanation=run.explanation, severe_override=run.severe_override, checks=[CheckOut(**c) for c in run.checks],
        flags=[FlagOut.model_validate(f) for f in fl], evidence=[EvidenceOut.model_validate(e) for e in ev], recommendations=run.recommendations,
        providers_used=run.providers_used, ai_review=run.ai_review, checked_at=run.checked_at,
        automation_blocked=automation_blocked(run.verdict, run.risk_level, run.score, run.coverage_done, run.coverage_total, min_score=min_score, min_coverage_ratio=min_cov),
    )


def extract_for_text(text: str, source_type: str = "user_submitted") -> ExtractedOpportunity:
    return extract_deterministic(text, source_type=source_type)
