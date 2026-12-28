from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...models import Application, ApplicationEvent, ApprovalItem, CoverLetter, EmailDraft, Opportunity, ProviderConnection, User
from ...models.base import utcnow
from ...schemas.common import Message
from ...services.applications.core import (
    ALL_STATUSES,
    USER_SETTABLE,
    ExecError,
    event,
    execute_approval,
    gate_reason,
    get_or_create_application,
    prepare_pack,
    propose_actions,
    refresh_scores,
    reject_approval,
)
from ...services.opportunities import latest_run
from ...services.outreach.sender import save_connection
from ...services.profile import cloud_allowed
from ..deps import _aware, audit, get_current_user, owned

router = APIRouter(tags=["applications"])


def app_out(db: Session, a: Application, detail: bool = False) -> dict:
    o = db.get(Opportunity, a.opportunity_id)
    d = {
        "id": a.id, "opportunity_id": a.opportunity_id, "company": o.company if o else "", "role": o.role if o else "", "location": o.location if o else "", "source": o.source_type if o else "",
        "status": a.status, "submission_mode": a.submission_mode, "external_id": a.external_id, "official_url": a.official_url, "resume_version_id": a.resume_version_id, "cover_letter_id": a.cover_letter_id,
        "email_draft_id": a.email_draft_id, "credibility_score": a.credibility_score, "credibility_verdict": a.credibility_verdict, "match_score": a.match_score, "applied_at": a.applied_at,
        "followup_at": a.followup_at, "notes": a.notes, "updated_at": a.updated_at, "created_at": a.created_at,
        "status_note": {"HANDOFF_READY": "Prepared. You still need to submit on the employer's site, then confirm here.", "EMAILED": "You applied by email. The email service accepted it; that does not mean the employer has read it.", "SUBMITTED": "Submitted through the employer's job-board API.", "USER_CONFIRMED_SUBMITTED": "You confirmed you submitted this yourself."}.get(a.status, ""),
    }
    if detail:
        d["answers"] = a.answers
        d["provider_response"] = a.provider_response
        d["timeline"] = [{"actor": e.actor, "event": e.event, "detail": e.detail, "at": e.created_at} for e in db.scalars(select(ApplicationEvent).where(ApplicationEvent.application_id == a.id).order_by(ApplicationEvent.created_at.desc())).all()]
        d["approvals"] = [{"id": i.id, "kind": i.kind, "status": i.status, "title": i.title} for i in db.scalars(select(ApprovalItem).where(ApprovalItem.application_id == a.id).order_by(ApprovalItem.created_at.desc())).all()]
    return d


class CreateIn(BaseModel):
    opportunity_id: str


@router.post("/applications", status_code=201)
def create_application(body: CreateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    opp = owned(db, Opportunity, body.opportunity_id, user)
    a, created = get_or_create_application(db, user, opp)
    if not created:
        raise HTTPException(409, {"message": "You are already tracking this opportunity.", "application_id": a.id})
    refresh_scores(db, a)
    run = latest_run(db, opp.id)
    if run and run.risk_level in ("high", "severe"):
        a.status = "HIGH_RISK"
    db.commit()
    return app_out(db, a)


@router.get("/applications")
def list_applications(status: str = "", q: str = "", limit: int = Query(200, le=500), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Application).where(Application.user_id == user.id)
    if status:
        stmt = stmt.where(Application.status == status)
    rows = db.scalars(stmt.order_by(Application.updated_at.desc()).limit(limit)).all()
    out = [app_out(db, a) for a in rows]
    if q:
        ql = q.lower()
        out = [a for a in out if ql in a["company"].lower() or ql in a["role"].lower()]
    return {"applications": out, "statuses": ALL_STATUSES}


@router.get("/applications/reminders")
def reminders(days: int = 7, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    horizon = utcnow() + timedelta(days=days)
    rows = db.scalars(select(Application).where(Application.user_id == user.id, Application.followup_at.is_not(None), Application.followup_at <= horizon, Application.status.not_in(("REJECTED", "WITHDRAWN", "CANCELLED", "OFFER"))).order_by(Application.followup_at)).all()
    return [{**app_out(db, a), "overdue": _aware(a.followup_at) < utcnow()} for a in rows]


@router.get("/applications/{aid}")
def get_application(aid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return app_out(db, owned(db, Application, aid, user), detail=True)


class PatchIn(BaseModel):
    status: str | None = None
    notes: str | None = Field(None, max_length=5000)
    followup_at: datetime | None = None
    clear_followup: bool = False
    applied_at: datetime | None = None
    official_url: str | None = Field(None, max_length=1000)


@router.patch("/applications/{aid}")
def patch_application(aid: str, body: PatchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = owned(db, Application, aid, user)
    if body.status and body.status != a.status:
        if body.status not in ALL_STATUSES:
            raise HTTPException(422, "Unknown status.")
        if body.status not in USER_SETTABLE:
            raise HTTPException(422, "That status is set by HireCheck. SUBMITTED only comes from an employer job-board response, and HANDOFF_READY from an approved handoff.")
        event(db, user.id, a.id, "status_changed", f"{a.status} → {body.status}", "user")
        a.status = body.status
        if body.status == "USER_CONFIRMED_SUBMITTED" and not a.applied_at:
            a.applied_at = utcnow()
            a.submission_mode = a.submission_mode or "manual"
    if body.notes is not None:
        a.notes = body.notes
    if body.clear_followup:
        a.followup_at = None
    elif body.followup_at:
        a.followup_at = body.followup_at
    if body.applied_at:
        a.applied_at = body.applied_at
    if body.official_url is not None:
        a.official_url = body.official_url
    db.commit()
    return app_out(db, a, detail=True)


@router.post("/applications/{aid}/prepare")
async def prepare(aid: str, use_ai: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = owned(db, Application, aid, user)
    opp = db.get(Opportunity, a.opportunity_id)
    pack = await prepare_pack(db, user, opp, use_ai=use_ai, allow_cloud=cloud_allowed(db, user, "profile"))
    a.resume_version_id, a.cover_letter_id, a.answers = pack["resume_version_id"], pack["cover_letter_id"], pack["answers"]
    if a.status in ("DISCOVERED", "DRAFT", "MATCHED", "NEEDS_REVIEW", "VERIFYING"):
        a.status = "PREPARATION_READY"
    event(db, user.id, a.id, "pack_prepared", "Resume, cover letter and answer sheet prepared", "user")
    refresh_scores(db, a)
    db.commit()
    return {**app_out(db, a, detail=True), "pack": pack}


class SubmitIn(BaseModel):
    acknowledge_risk: bool = False


@router.post("/applications/{aid}/submit")
def request_submission(aid: str, body: SubmitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Never submits. It queues exactly what would happen for your approval in the Approval Queue."""
    a = owned(db, Application, aid, user)
    opp = db.get(Opportunity, a.opportunity_id)
    why = gate_reason(db, user, opp)
    if why and not body.acknowledge_risk:
        raise HTTPException(409, f"{why} Review the verification report first.")
    if not a.resume_version_id:
        raise HTTPException(409, "Prepare the application pack first.")
    items = propose_actions(db, user, opp, a)
    db.commit()
    return {"approvals": [{"id": i.id, "kind": i.kind, "title": i.title, "payload": i.payload} for i in items], "message": "Waiting for your approval in the Approval Queue." if items else "Nothing new to approve."}


@router.post("/applications/{aid}/confirm-submitted")
def confirm_submitted(aid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = owned(db, Application, aid, user)
    if a.status == "SUBMITTED":
        raise HTTPException(409, "The employer's job board already confirmed this submission.")
    a.status, a.submission_mode, a.applied_at = "USER_CONFIRMED_SUBMITTED", a.submission_mode or "manual", a.applied_at or utcnow()
    if not a.followup_at:
        a.followup_at = utcnow() + timedelta(days=7)
    event(db, user.id, a.id, "user_confirmed_submitted", "You confirmed you submitted this on the employer's site", "user")
    db.commit()
    return app_out(db, a, detail=True)


@router.delete("/applications/{aid}", response_model=Message)
def delete_application(aid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, Application, aid, user))
    db.commit()
    return Message(message="Application removed from the tracker.")


# ===================== approvals =====================
def approval_out(i: ApprovalItem) -> dict:
    return {"id": i.id, "kind": i.kind, "status": i.status, "title": i.title, "payload": i.payload, "application_id": i.application_id, "opportunity_id": i.opportunity_id, "email_draft_id": i.email_draft_id,
            "agent_run_id": i.agent_run_id, "result": i.result, "created_at": i.created_at, "decided_at": i.decided_at, "executed_at": i.executed_at}


@router.get("/approvals")
def list_approvals(status: str = "PENDING", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(ApprovalItem).where(ApprovalItem.user_id == user.id)
    if status != "ALL":
        stmt = stmt.where(ApprovalItem.status == status)
    return [approval_out(i) for i in db.scalars(stmt.order_by(ApprovalItem.created_at.desc()).limit(200))]


class ApproveIn(BaseModel):
    acknowledge_risk: bool = False
    confirmed_accurate: bool = False  # the user has read the email and its attachments


@router.post("/approvals/{iid}/approve")
async def approve(iid: str, body: ApproveIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = owned(db, ApprovalItem, iid, user)
    if body.confirmed_accurate and item.kind == "SEND_EMAIL" and item.status == "PENDING" and item.email_draft_id:
        from .resumes import approve_letter, export_resume, get_resume, review_resume

        for f in owned(db, EmailDraft, item.email_draft_id, user).attachments or []:
            if f.get("type") == "resume" and not get_resume(f["id"], user, db)["has_pdf"]:
                review_resume(f["id"], user, db)
                export_resume(f["id"], user, db)
            elif f.get("type") == "cover_letter" and not owned(db, CoverLetter, f["id"], user).pdf_path:
                approve_letter(f["id"], user, db)
    try:
        item = await execute_approval(db, user, item, acknowledge_risk=body.acknowledge_risk)
    except ExecError as e:
        raise HTTPException(e.status, e.message)
    return approval_out(item)


@router.post("/approvals/{iid}/reject")
def reject(iid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = owned(db, ApprovalItem, iid, user)
    try:
        item = reject_approval(db, user, item)
    except ExecError as e:
        raise HTTPException(e.status, e.message)
    return approval_out(item)


# ===================== employer-side ATS credentials =====================
class AtsCredIn(BaseModel):
    api_key: str = Field(..., min_length=8, max_length=300)


@router.get("/ats/connections")
def ats_connections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id, ProviderConnection.provider.in_(("greenhouse", "lever")))).all()
    return {"connections": [{"provider": r.provider, "status": r.status} for r in rows],
            "note": "Only an authorised employer account can generate these keys. Ordinary candidates should use the official-site handoff, which needs no credentials."}


@router.put("/ats/connections/{provider}", response_model=Message)
def put_ats(provider: str, body: AtsCredIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if provider not in ("greenhouse", "lever"):
        raise HTTPException(404, "Not found.")
    save_connection(db, user, provider, {"api_key": body.api_key.strip()}, f"{provider} employer credential")
    audit(db, user, "ats.credential_saved", "provider_connection", provider)
    db.commit()
    return Message(message="Saved and encrypted. It is used only on the server after you approve a specific submission.")


@router.delete("/ats/connections/{provider}", response_model=Message)
def delete_ats(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(delete(ProviderConnection).where(ProviderConnection.user_id == user.id, ProviderConnection.provider == provider))
    db.commit()
    return Message(message="Credential deleted.")
