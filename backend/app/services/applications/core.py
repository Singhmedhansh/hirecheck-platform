"""Application tracking, preparation packs, proposed actions and approved execution.

Hard rules enforced here (not in the UI):
  * Nothing external happens except inside `execute_approval`, which requires an APPROVED item owned by the user.
  * High-risk / insufficient-evidence opportunities are refused again at execution time.
  * An official-site handoff is HANDOFF_READY, never SUBMITTED. Only a provider-confirmed API response sets SUBMITTED.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.security import storage_path
from ...models import (
    Application,
    ApplicationEvent,
    ApprovalItem,
    CoverLetter,
    EmailDraft,
    MatchRun,
    Opportunity,
    ProviderConnection,
    ResumeVersion,
    User,
)
from ...models.base import utcnow
from ...providers.ats.base import GreenhouseSubmission, LeverSubmission, parse_ats_url
from .. import container
from ..matching.engine import compute_match
from ..opportunities import latest_run
from ..outreach.contacts import is_for_applications
from ..outreach.drafts import cover_letter_template, email_template
from ..outreach.sender import SendError, get_connection, load_secret, send_draft
from ..profile import confirmed_facts, get_or_create_profile, unconfirmed_count
from ..resume.tailor import build_resume
from ..verification.engine import automation_blocked

log = logging.getLogger(__name__)

# status vocabulary
ALL_STATUSES = [
    "DRAFT", "DISCOVERED", "VERIFYING", "NEEDS_REVIEW", "HIGH_RISK", "MATCHED", "PREPARATION_READY", "AWAITING_APPROVAL", "SUBMITTED", "EMAILED",
    "HANDOFF_READY", "USER_CONFIRMED_SUBMITTED", "INTERVIEW", "OFFER", "REJECTED", "WITHDRAWN", "FAILED", "CANCELLED",
]
# What a person may set by hand. SUBMITTED, EMAILED, HANDOFF_READY and AWAITING_APPROVAL are system-controlled.
USER_SETTABLE = {"DRAFT", "DISCOVERED", "NEEDS_REVIEW", "MATCHED", "PREPARATION_READY", "USER_CONFIRMED_SUBMITTED", "INTERVIEW", "OFFER", "REJECTED", "WITHDRAWN", "CANCELLED"}


def event(db: Session, user_id: str, app_id: str, name: str, detail: str = "", actor: str = "system") -> None:
    db.add(ApplicationEvent(user_id=user_id, application_id=app_id, actor=actor, event=name, detail=detail[:1000]))


def get_or_create_application(db: Session, user: User, opp: Opportunity, status: str = "DISCOVERED") -> tuple[Application, bool]:
    a = db.scalar(select(Application).where(Application.user_id == user.id, Application.opportunity_id == opp.id))
    if a:
        return a, False
    a = Application(user_id=user.id, opportunity_id=opp.id, status=status, official_url=opp.application_url or opp.source_url)
    db.add(a)
    db.flush()
    event(db, user.id, a.id, "created", f"Tracking {opp.role} at {opp.company}", "user")
    return a, True


def refresh_scores(db: Session, a: Application) -> None:
    run = latest_run(db, a.opportunity_id)
    if run:
        a.credibility_score, a.credibility_verdict = run.score, run.verdict
    m = db.scalar(select(MatchRun).where(MatchRun.opportunity_id == a.opportunity_id, MatchRun.user_id == a.user_id).order_by(MatchRun.created_at.desc()).limit(1))
    if m:
        a.match_score = m.score


def gate_reason(db: Session, user: User, opp: Opportunity) -> str | None:
    """Why this opportunity may not enter an automated/approved application path, or None."""
    from ...models import UserSettings

    run = latest_run(db, opp.id)
    if run is None:
        return "This opportunity has not been verified yet."
    us = db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    cfg = (us.agent_settings_json if us else {}) or {}
    return automation_blocked(run.verdict, run.risk_level, run.score, run.coverage_done, run.coverage_total, min_score=float(cfg.get("min_credibility", 0)), min_coverage_ratio=float(cfg.get("min_coverage", 0)) / 100)


# ---------------- preparation pack ----------------
def answer_sheet(db: Session, user: User, opp: Opportunity, eligibility: list[str]) -> dict:
    facts = confirmed_facts(get_or_create_profile(db, user))
    p = facts["profile"]
    ed = facts["educations"][0] if facts["educations"] else {}
    return {
        "contact": {"name": p["full_name"], "email": p["email"], "phone": p["phone"], "location": ", ".join(x for x in (p["city"], p["country"]) if x), "links": [u for u in (p["linkedin_url"], p["github_url"], p["portfolio_url"]) if u]},
        "education": {"institution": ed.get("institution", ""), "degree": ed.get("degree", ""), "field": ed.get("field_of_study", ""), "years": f"{ed.get('start_year') or ''}-{ed.get('end_year') or ''}".strip("-")},
        "skills": [s["name"] for s in facts["skills"]][:20],
        "needs_your_confirmation": eligibility + ["Work authorisation, salary expectations and any demographic questions are for you to answer yourself; HireCheck does not answer them."],
    }


async def prepare_pack(db: Session, user: User, opp: Opportunity, *, use_ai: bool = False, allow_cloud: bool = False) -> dict:
    """Create (or reuse) a resume version and cover letter for this opportunity. Does not export, send or submit anything."""
    profile = get_or_create_profile(db, user)
    facts = confirmed_facts(profile)
    job = {"role": opp.role, "company": opp.company, "required_skills": opp.required_skills, "preferred_skills": opp.preferred_skills, "recruiter_name": opp.recruiter_name, "location": opp.location}
    resume = db.scalar(select(ResumeVersion).where(ResumeVersion.user_id == user.id, ResumeVersion.opportunity_id == opp.id).order_by(ResumeVersion.created_at.desc()).limit(1))
    if resume is None:
        content, source_facts, warnings, by = await build_resume(facts, job, router=container.get_router(user.id), allow_cloud=allow_cloud, use_ai=use_ai)
        uc = unconfirmed_count(profile)
        if uc:
            warnings.append(f"{uc} unconfirmed profile item(s) were left out.")
        resume = ResumeVersion(user_id=user.id, opportunity_id=opp.id, version=1, content=content, source_facts=source_facts, warnings=warnings, generated_by=by, title=f"Resume for {opp.role} at {opp.company}".strip())
        db.add(resume)
    letter = db.scalar(select(CoverLetter).where(CoverLetter.user_id == user.id, CoverLetter.opportunity_id == opp.id).order_by(CoverLetter.created_at.desc()).limit(1))
    if letter is None:
        letter = CoverLetter(user_id=user.id, opportunity_id=opp.id, content=cover_letter_template(facts, job, "professional"), generated_by="template")
        db.add(letter)
    db.flush()
    m = db.scalar(select(MatchRun).where(MatchRun.opportunity_id == opp.id, MatchRun.user_id == user.id).order_by(MatchRun.created_at.desc()).limit(1))
    return {"resume_version_id": resume.id, "cover_letter_id": letter.id, "answers": answer_sheet(db, user, opp, m.eligibility_questions if m else []), "needs_review": not resume.factual_reviewed}


def authorised_connector(db: Session, user: User, opp: Opportunity) -> tuple[str, dict] | None:
    """Return (provider, secret) only if the user stored employer-side credentials for this opportunity's ATS."""
    parsed = parse_ats_url(opp.application_url) or parse_ats_url(opp.source_url)
    provider = opp.ats or (parsed[0] if parsed else "")
    if provider not in ("greenhouse", "lever"):
        return None
    conn = get_connection(db, user, provider)
    sec = load_secret(conn) if conn else None
    if not sec or not sec.get("api_key"):
        return None
    board = opp.ats_board or (parsed[1] if parsed else "")
    jid = opp.external_id or (parsed[2] if parsed else "")
    if not board or not jid:
        return None
    return provider, {**sec, "board": board, "job_id": jid}


def propose_actions(db: Session, user: User, opp: Opportunity, app: Application, *, run_id: str | None = None, email: dict | None = None, use_listing_email: bool = True) -> list[ApprovalItem]:
    """Queue the external actions for the user's approval. Never executes anything."""
    items: list[ApprovalItem] = []
    existing = {(i.kind) for i in db.scalars(select(ApprovalItem).where(ApprovalItem.user_id == user.id, ApprovalItem.application_id == app.id, ApprovalItem.status == "PENDING"))}
    resume = db.get(ResumeVersion, app.resume_version_id) if app.resume_version_id else None
    letter = db.get(CoverLetter, app.cover_letter_id) if app.cover_letter_id else None
    files = [f for f in ({"type": "resume", "id": resume.id} if resume else None, {"type": "cover_letter", "id": letter.id} if letter else None) if f]

    to, source = (email["to"], email["source"]) if email else (opp.recruiter_email if use_listing_email and is_for_applications(opp.recruiter_email, opp.raw_text or opp.description or "") else "", "Recruiter address stated in the job listing")
    if to and "SEND_EMAIL" not in existing and not gate_reason(db, user, opp):
        facts = confirmed_facts(get_or_create_profile(db, user))
        subj, body = email_template(facts, {"role": opp.role, "company": opp.company, "recruiter_name": opp.recruiter_name, "required_skills": opp.required_skills, "preferred_skills": opp.preferred_skills}, "professional")
        if email:
            subj, body = email["subject"], email["body"]
        d = EmailDraft(user_id=user.id, opportunity_id=opp.id, recipient=to, recipient_source=source, subject=subj, body=body, attachments=files, generated_by=email["by"] if email else "template")
        db.add(d)
        db.flush()
        app.email_draft_id = d.id
        it = ApprovalItem(user_id=user.id, kind="SEND_EMAIL", title=f"Email {to} about {opp.role} at {opp.company}", agent_run_id=run_id, opportunity_id=opp.id, application_id=app.id, email_draft_id=d.id,
                          payload={"to": d.recipient, "source": d.recipient_source, "subject": d.subject, "body": d.body, "attachments": ["Resume (PDF)", "Cover letter (PDF)"][: len(files)], "resume_id": resume.id if resume else "", "written_by": d.generated_by, "note": "Your resume and cover letter are attached once you confirm they are accurate."})
        db.add(it)
        items.append(it)
    if "SUBMIT_APPLICATION" not in existing and "OPEN_HANDOFF" not in existing:
        conn = authorised_connector(db, user, opp)
        if conn:
            kind, payload = "SUBMIT_APPLICATION", {"provider": conn[0], "board": conn[1]["board"], "job_id": conn[1]["job_id"], "company": opp.company, "role": opp.role, "attachments": ["Resume (PDF)"], "note": "Submits through the employer's job-board API using the credential you saved."}
        else:
            kind, payload = "OPEN_HANDOFF", {"url": app.official_url or opp.application_url or opp.source_url, "company": opp.company, "role": opp.role, "note": "Opens the employer's official application page. You submit it yourself, then confirm in HireCheck."}
        it = ApprovalItem(user_id=user.id, kind=kind, title=f"{'Submit' if kind == 'SUBMIT_APPLICATION' else 'Open the official application for'} {opp.role} at {opp.company}", agent_run_id=run_id, opportunity_id=opp.id, application_id=app.id, payload=payload)
        db.add(it)
        items.append(it)
    if items:
        app.status = "AWAITING_APPROVAL"
        event(db, user.id, app.id, "approval_requested", ", ".join(i.kind for i in items), "agent" if run_id else "user")
    return items


# ---------------- execution (the only place external actions run) ----------------
class ExecError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


async def execute_approval(db: Session, user: User, item: ApprovalItem, *, acknowledge_risk: bool = False) -> ApprovalItem:
    if item.user_id != user.id:
        raise ExecError(404, "Not found.")
    if item.status != "PENDING":
        raise ExecError(409, f"This request was already {item.status.lower()}.")
    # mark approved first and persist: approval is per-action and recorded before anything external happens
    item.status, item.decided_at = "APPROVED", utcnow()
    db.commit()
    app = db.get(Application, item.application_id) if item.application_id else None
    opp = db.get(Opportunity, item.opportunity_id) if item.opportunity_id else None

    if opp is not None and item.kind in ("SUBMIT_APPLICATION", "OPEN_HANDOFF"):
        why = gate_reason(db, user, opp)
        if why and not acknowledge_risk:
            item.status, item.result = "FAILED", {"error": f"Blocked: {why}"}
            db.commit()
            raise ExecError(409, f"Blocked: {why} Review the verification report. Nothing was done.")

    try:
        if item.kind == "SEND_EMAIL":
            draft = db.get(EmailDraft, item.email_draft_id)
            if draft is None:
                raise ExecError(404, "The email draft no longer exists.")
            # the user may have edited the draft in the queue; send what is stored now
            try:
                draft = await send_draft(db, user, draft, acknowledge_risk=acknowledge_risk)
            except SendError as e:
                item.status, item.result = "FAILED", {"error": e.message}
                db.commit()
                raise ExecError(e.status, e.message)
            ok = draft.status in ("SENT", "SEND_STATUS_UNKNOWN")
            item.status = "EXECUTED" if draft.status == "SENT" else "FAILED"
            item.result = {"email_status": draft.status, "error": draft.error}
            if app:
                event(db, user.id, app.id, "email_" + draft.status.lower(), draft.error or f"To {draft.recipient}", "user")
                if draft.status == "SENT":
                    app.status, app.submission_mode, app.applied_at = "EMAILED", "email", draft.sent_at
        elif item.kind == "OPEN_HANDOFF":
            assert app is not None
            app.status, app.submission_mode = "HANDOFF_READY", "handoff"
            item.status, item.result = "EXECUTED", {"url": item.payload.get("url"), "message": "Open the official page, submit there, then confirm in HireCheck."}
            event(db, user.id, app.id, "handoff_ready", item.payload.get("url", ""), "user")
        elif item.kind == "SUBMIT_APPLICATION":
            assert app is not None and opp is not None
            conn = authorised_connector(db, user, opp)
            if conn is None:
                app.status, app.submission_mode = "HANDOFF_READY", "handoff"
                item.status, item.result = "EXECUTED", {"fallback": "handoff", "url": app.official_url, "message": "No authorised employer credential is stored, so this is an official-site handoff."}
                event(db, user.id, app.id, "handoff_ready", "No authorised ATS credential", "system")
            else:
                provider, sec = conn
                resume = db.get(ResumeVersion, app.resume_version_id) if app.resume_version_id else None
                if resume is None or not resume.pdf_path or not resume.factual_reviewed:
                    raise ExecError(409, "Review and export the resume before submitting.")
                data = storage_path(get_settings().generated_dir, resume.pdf_path).read_bytes()
                facts = confirmed_facts(get_or_create_profile(db, user))["profile"]
                first, _, last = facts["full_name"].partition(" ")
                client = container.get_http_client()
                sub = GreenhouseSubmission(sec["api_key"], client=client) if provider == "greenhouse" else LeverSubmission(sec["api_key"], client=client)
                # NOT retried automatically: a repeated POST could duplicate the application.
                result = await sub.submit(board=sec["board"], job_id=sec["job_id"], candidate={"first_name": first, "last_name": last or first, "email": facts["email"], "phone": facts["phone"]}, resume_bytes=data, resume_name="resume.pdf", answers={})
                app.provider_response = {"status": result.status, "http_status": result.http_status, "message": result.message}
                if result.status == "SUBMITTED":
                    app.status, app.submission_mode, app.external_id, app.applied_at = "SUBMITTED", "api", result.external_id, utcnow()
                    item.status, item.result = "EXECUTED", {"external_id": result.external_id, "message": result.message}
                    event(db, user.id, app.id, "submitted_via_api", f"{provider}: {result.external_id}", "user")
                elif result.status == "UNKNOWN":
                    app.status = "NEEDS_REVIEW"
                    item.status, item.result = "FAILED", {"unknown": True, "error": result.message}
                    event(db, user.id, app.id, "submission_status_unknown", result.message, "system")
                else:
                    app.status = "FAILED"
                    item.status, item.result = "FAILED", {"error": result.message}
                    event(db, user.id, app.id, "submission_failed", result.message, "system")
        item.executed_at = utcnow()
        from ...api.deps import audit

        audit(db, user, "approval.executed", "approval", item.id, kind=item.kind, status=item.status)
        db.commit()
        return item
    except ExecError:
        raise
    except Exception:
        log.exception("approval execution failed")
        item.status, item.result = "FAILED", {"error": "Something went wrong. Nothing further was done."}
        db.commit()
        raise ExecError(500, "Something went wrong. Check the application's timeline before trying again.")


def reject_approval(db: Session, user: User, item: ApprovalItem) -> ApprovalItem:
    if item.status != "PENDING":
        raise ExecError(409, f"This request was already {item.status.lower()}.")
    item.status, item.decided_at = "REJECTED", utcnow()
    if item.email_draft_id:
        d = db.get(EmailDraft, item.email_draft_id)
        if d and d.status == "DRAFT":
            d.status = "CANCELLED"
    if item.application_id:
        app = db.get(Application, item.application_id)
        others = db.scalar(select(func.count()).select_from(ApprovalItem).where(ApprovalItem.application_id == item.application_id, ApprovalItem.status == "PENDING", ApprovalItem.id != item.id)) or 0
        if app and app.status == "AWAITING_APPROVAL" and others == 0:
            app.status = "PREPARATION_READY"
        if app:
            event(db, user.id, app.id, "approval_rejected", item.kind, "user")
    db.commit()
    return item
