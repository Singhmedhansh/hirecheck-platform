from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.database import get_db
from ...core.security import token_digest
from ...models import EmailDraft, OAuthState, Opportunity, ProviderConnection, ResumeVersion, User
from ...models.base import utcnow
from ...providers.email.base import SmtpProvider, email_from_id_token, google_auth_url, google_exchange_code, mailto_url, pkce_pair
from ...schemas.common import Message
from ...services import container
from ...services.outreach.drafts import TONES, ai_text, compose_application, email_template, split_subject
from ...services.applications.core import event, get_or_create_application, refresh_scores
from ...services.outreach.contacts import as_dicts, find_hiring_contacts
from ...services.outreach.sender import EDITABLE, SendError, build_provider, daily_limit, get_connection, platform_sender_ready, save_connection, send_draft, sent_today, validate_recipient
from ...services.profile import cloud_allowed, confirmed_facts, get_or_create_profile
from ..deps import _aware, audit, get_current_user, owned, rate_limit
from .resumes import GenerateIn, export_resume, generate_resume, get_resume, job_dict, review_resume

router = APIRouter(prefix="/outreach", tags=["outreach"])


def draft_out(d: EmailDraft) -> dict:
    return {
        "id": d.id, "opportunity_id": d.opportunity_id, "recipient": d.recipient, "recipient_source": d.recipient_source, "subject": d.subject, "body": d.body, "tone": d.tone,
        "attachments": d.attachments, "status": d.status, "provider": d.provider, "error": d.error, "generated_by": d.generated_by,
        "sent_at": d.sent_at, "created_at": d.created_at, "updated_at": d.updated_at,
        "status_note": {
            "DRAFT": "Draft. Nothing has been sent.",
            "DRAFT_OPENED_NOT_SENT": "Not sent — finish sending in your email app.",
            "SENDING": "Sending…",
            "SENT": "Sent.",
            "FAILED": "Not sent. The draft is kept so you can try again.",
            "SEND_STATUS_UNKNOWN": "Send status unknown. Check your Sent folder, then record the outcome.",
            "CANCELLED": "Cancelled.",
        }.get(d.status, ""),
    }


class DraftIn(BaseModel):
    opportunity_id: str | None = None
    recipient: str = Field("", max_length=254)
    recipient_source: str = Field("", max_length=300)
    tone: str = "professional"
    use_ai: bool = False
    attachments: list[dict] = Field(default_factory=list, max_length=4)


@router.post("/draft", status_code=201)
async def create_draft(body: DraftIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.tone not in TONES:
        raise HTTPException(422, "Tone must be professional, concise or warm.")
    opp = owned(db, Opportunity, body.opportunity_id, user) if body.opportunity_id else None
    recipient = ""
    if body.recipient.strip():
        try:
            recipient = validate_recipient(body.recipient)
        except SendError as e:
            raise HTTPException(e.status, e.message)
        if not body.recipient_source.strip():
            raise HTTPException(422, "Say where this address came from. HireCheck does not use guessed addresses.")
    facts = confirmed_facts(get_or_create_profile(db, user))
    if not facts["profile"]["full_name"]:
        raise HTTPException(422, "Add your name to your profile first.")
    job = job_dict(opp)
    subject, text, by, warnings = *email_template(facts, job, body.tone), "template", []
    if body.use_ai:
        t, prov, warnings = await ai_text("recruiter email", facts, job, body.tone, container.get_router(user.id), cloud_allowed(db, user, "profile"))
        if t:
            s2, b2 = split_subject(t)
            subject, text, by = s2 or subject, b2, f"ai:{prov}"
    d = EmailDraft(user_id=user.id, opportunity_id=opp.id if opp else None, recipient=recipient, recipient_source=body.recipient_source.strip(), subject=subject, body=text, tone=body.tone, attachments=body.attachments, generated_by=by)
    db.add(d)
    db.commit()
    return {**draft_out(d), "warnings": warnings}


@router.get("/drafts")
def list_drafts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(EmailDraft).where(EmailDraft.user_id == user.id).order_by(EmailDraft.created_at.desc()).limit(100)).all()
    return {"drafts": [draft_out(d) for d in rows], "sent_today": sent_today(db, user), "daily_limit": daily_limit(db, user)}


@router.get("/drafts/{did}")
def get_draft(did: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return draft_out(owned(db, EmailDraft, did, user))


class DraftEdit(BaseModel):
    recipient: str | None = Field(None, max_length=254)
    recipient_source: str | None = Field(None, max_length=300)
    subject: str | None = Field(None, max_length=300)
    body: str | None = Field(None, max_length=8000)
    attachments: list[dict] | None = Field(None, max_length=4)


@router.put("/drafts/{did}")
def edit_draft(did: str, body: DraftEdit, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = owned(db, EmailDraft, did, user)
    if d.status not in EDITABLE:
        raise HTTPException(409, "This email can no longer be edited.")
    data = body.model_dump(exclude_unset=True)
    if data.get("recipient"):
        try:
            data["recipient"] = validate_recipient(data["recipient"])
        except SendError as e:
            raise HTTPException(e.status, e.message)
    for k, v in data.items():
        setattr(d, k, v if v is not None else getattr(d, k))
    if d.status != "DRAFT":
        d.status, d.error = "DRAFT", ""
    db.commit()
    return draft_out(d)


@router.delete("/drafts/{did}", response_model=Message)
def cancel_draft(did: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = owned(db, EmailDraft, did, user)
    if d.status in ("SENT", "SENDING", "SEND_STATUS_UNKNOWN"):
        raise HTTPException(409, "A sent email cannot be cancelled.")
    d.status = "CANCELLED"
    db.commit()
    return Message(message="Draft cancelled.")


@router.post("/drafts/{did}/mailto")
def open_mailto(did: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A draft handoff. HireCheck cannot know whether you send it, so it is never shown as sent."""
    d = owned(db, EmailDraft, did, user)
    if d.status in ("SENT", "SENDING", "SEND_STATUS_UNKNOWN"):
        raise HTTPException(409, "This email was already sent.")
    if d.recipient:
        validate_recipient(d.recipient)
    d.status = "DRAFT_OPENED_NOT_SENT"
    db.commit()
    return {"url": mailto_url(d.recipient, d.subject, d.body), "status": d.status, "message": "Not sent — finish sending in your email app. Attachments cannot be added through a mailto link; attach your resume there."}


class SendIn(BaseModel):
    acknowledge_risk: bool = False
    provider: str | None = Field(None, pattern="^(gmail|smtp|resend)$")


@router.post("/drafts/{did}/approve-and-send")
async def approve_and_send(did: str, body: SendIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = owned(db, EmailDraft, did, user)
    try:
        d = await send_draft(db, user, d, acknowledge_risk=body.acknowledge_risk, provider_name=body.provider)
    except SendError as e:
        raise HTTPException(e.status, e.message)
    return draft_out(d)


# ===================== apply by email =====================
class PrepareIn(BaseModel):
    opportunity_id: str
    use_ai: bool = False


@router.post("/applications/prepare", status_code=201, dependencies=[Depends(rate_limit("email_apply", 10))])
async def prepare_application(body: PrepareIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Build everything for one emailed application. Nothing is sent, and the resume still needs the user's review."""
    opp = owned(db, Opportunity, body.opportunity_id, user)
    facts = confirmed_facts(get_or_create_profile(db, user))
    if not facts["profile"]["full_name"]:
        raise HTTPException(422, "Add your name to your profile first.")
    db.commit()  # never hold a write lock across a network call
    contacts = as_dicts(await find_hiring_contacts(opp, container.get_fetcher(), container.get_search(user.id)))
    best = next((c for c in contacts if c["kind"] != "unconfirmed"), None)  # an unconfirmed address is the user's call
    resume = await generate_resume(GenerateIn(opportunity_id=opp.id, use_ai=body.use_ai), user, db)
    subject, text, skills, by, warnings = await compose_application(facts, job_dict(opp), container.get_router(user.id), use_ai=body.use_ai, allow_cloud=cloud_allowed(db, user, "profile"))
    d = EmailDraft(user_id=user.id, opportunity_id=opp.id, recipient=best["email"] if best else "", recipient_source=best["source"] if best else "", subject=subject, body=text, generated_by=by, attachments=[{"type": "resume", "id": resume["id"]}])
    db.add(d)
    db.commit()
    sender, provider = build_provider(db, user)
    return {"draft": draft_out(d), "warnings": warnings, "resume": resume, "contacts": contacts, "skills": skills, "sender": sender, "sender_address": getattr(provider, "address", "") if sender == "resend" else ""}


class SendApplicationIn(BaseModel):
    confirmed_accurate: bool
    acknowledge_risk: bool = False


@router.post("/drafts/{did}/send-application")
async def send_application(did: str, body: SendApplicationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The user approved this exact email and resume: export the reviewed resume, send once, then record it in the tracker."""
    d = owned(db, EmailDraft, did, user)
    if not d.opportunity_id:
        raise HTTPException(422, "This email is not linked to a job.")
    opp = owned(db, Opportunity, d.opportunity_id, user)
    if not body.confirmed_accurate:
        raise HTTPException(422, "Confirm that the resume and email are accurate before sending.")
    if d.status not in EDITABLE:
        raise HTTPException(409, "This application was already sent or cancelled. HireCheck will not send it twice.")
    rid = next((a.get("id", "") for a in d.attachments or [] if a.get("type") == "resume"), "")
    if not rid:
        raise HTTPException(409, "Attach a resume before applying.")
    if not get_resume(rid, user, db)["has_pdf"]:
        review_resume(rid, user, db)
        export_resume(rid, user, db)
    try:
        d = await send_draft(db, user, d, acknowledge_risk=body.acknowledge_risk)
    except SendError as e:
        raise HTTPException(e.status, e.message)
    if d.status == "SENT":
        a, _ = get_or_create_application(db, user, opp)
        a.status, a.submission_mode, a.applied_at = "EMAILED", "email", d.sent_at
        a.resume_version_id, a.email_draft_id = db.get(ResumeVersion, rid).id, d.id
        refresh_scores(db, a)
        event(db, user.id, a.id, "applied_by_email", f"To {d.recipient}. {d.recipient_source}", "user")
        db.commit()
    return draft_out(d)


class ReconcileIn(BaseModel):
    outcome: str = Field(..., pattern="^(sent|not_sent)$")


@router.post("/drafts/{did}/reconcile")
def reconcile(did: str, body: ReconcileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = owned(db, EmailDraft, did, user)
    if d.status != "SEND_STATUS_UNKNOWN":
        raise HTTPException(409, "Only emails with an unknown send status can be reconciled.")
    d.status = "SENT" if body.outcome == "sent" else "FAILED"
    d.error = "" if body.outcome == "sent" else "You confirmed this email was not sent."
    if body.outcome == "not_sent":
        d.sent_at = None
    audit(db, user, "email.reconciled", "email_draft", d.id, outcome=body.outcome)
    db.commit()
    return draft_out(d)


# ===================== connections =====================
@router.get("/connections")
def connections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    rows = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id, ProviderConnection.provider.in_(("gmail", "smtp")))).all()
    return {
        "gmail_available": bool(s.google_client_id and s.google_client_secret),
        "connections": [{"provider": c.provider, "account": c.account_label, "status": c.status} for c in rows],  # secrets are never returned
        "platform_sender": platform_sender_ready(user),
        "mailto": True,
        "daily_limit": daily_limit(db, user),
        "sent_today": sent_today(db, user),
    }


@router.get("/google/start")
def google_start(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    if not (s.google_client_id and s.google_client_secret):
        raise HTTPException(409, "Gmail sign-in is not set up on this server yet. Use SMTP or the mailto option meanwhile.")
    from ...core.security import new_token

    state = new_token()
    verifier, challenge = pkce_pair()
    db.execute(delete(OAuthState).where(OAuthState.expires_at < utcnow()))
    db.add(OAuthState(user_id=user.id, state_digest=token_digest(state), code_verifier=verifier, purpose="gmail", expires_at=utcnow() + timedelta(minutes=10)))
    db.commit()
    return {"url": google_auth_url(s.google_client_id, s.google_redirect_uri, state, challenge)}


@router.get("/google/callback")
async def google_callback(request: Request, code: str = "", state: str = "", error: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    back = f"{s.frontend_origin}/settings"
    if error or not code or not state:
        return RedirectResponse(f"{back}?gmail=cancelled", status_code=303)
    row = db.scalar(select(OAuthState).where(OAuthState.state_digest == token_digest(state)))
    # state must exist, be unexpired, be single-use, and belong to the signed-in user (blocks login-CSRF)
    if row is None or _aware(row.expires_at) < utcnow() or row.user_id != user.id:
        if row is not None:
            db.delete(row)
            db.commit()
        return RedirectResponse(f"{back}?gmail=invalid_state", status_code=303)
    verifier = row.code_verifier
    db.delete(row)
    db.commit()
    try:
        tok = await google_exchange_code(container.get_http_client(),client_id=s.google_client_id, client_secret=s.google_client_secret, code=code, redirect_uri=s.google_redirect_uri, verifier=verifier)
    except ValueError:
        return RedirectResponse(f"{back}?gmail=failed", status_code=303)
    refresh = tok.get("refresh_token")
    if not refresh or "gmail.send" not in str(tok.get("scope", "")):
        return RedirectResponse(f"{back}?gmail=no_permission", status_code=303)
    save_connection(db, user, "gmail", {"refresh_token": refresh}, email_from_id_token(tok.get("id_token", "")), {"scope": "gmail.send"})
    audit(db, user, "email.gmail_connected", "provider_connection", "gmail")
    db.commit()
    return RedirectResponse(f"{back}?gmail=connected", status_code=303)


class SmtpIn(BaseModel):
    host: str = Field(..., min_length=3, max_length=200)
    port: int = Field(587, ge=1, le=65535)
    username: str = Field(..., min_length=3, max_length=254)
    app_password: str = Field(..., min_length=4, max_length=200)
    from_name: str = Field("", max_length=120)
    use_tls: bool = True


@router.put("/connections/smtp", response_model=Message)
def put_smtp(body: SmtpIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    save_connection(db, user, "smtp", body.model_dump(), body.username, {"host": body.host, "port": body.port})
    audit(db, user, "email.smtp_saved", "provider_connection", "smtp")
    db.commit()
    return Message(message="SMTP saved. Use an app password, never your normal email password.")


@router.post("/connections/smtp/test")
def test_smtp(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    name, p = build_provider(db, user, "smtp")
    if not isinstance(p, SmtpProvider):
        raise HTTPException(409, "SMTP is not saved yet.")
    ok, msg = p.test_login()
    return {"ok": ok, "message": msg}


@router.delete("/connections/{provider}", response_model=Message)
def disconnect(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if provider not in ("gmail", "smtp"):
        raise HTTPException(404, "Not found.")
    db.execute(delete(ProviderConnection).where(ProviderConnection.user_id == user.id, ProviderConnection.provider == provider))
    audit(db, user, "email.disconnected", "provider_connection", provider)
    db.commit()
    return Message(message=f"{provider.title()} disconnected and its stored credentials were deleted.")
