"""Approved email sending. Backend-enforced: nothing is sent without an explicit call, once, within the daily limit."""
from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import timedelta

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.security import decrypt_secret, encrypt_secret, storage_path
from ...models import CoverLetter, EmailDraft, Opportunity, ProviderConnection, ResumeVersion, User, UserSettings
from ...models.base import utcnow
from ...providers.email.base import Attachment, GmailProvider, OutgoingEmail, ResendProvider, SmtpProvider
from .. import container
from ..opportunities import latest_run

log = logging.getLogger(__name__)

EDITABLE = ("DRAFT", "FAILED", "DRAFT_OPENED_NOT_SENT")


class SendError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


# ---------- connections ----------
def save_connection(db: Session, user: User, provider: str, secret: dict, account_label: str, meta: dict | None = None) -> ProviderConnection:
    row = db.scalar(select(ProviderConnection).where(ProviderConnection.user_id == user.id, ProviderConnection.provider == provider))
    if row is None:
        row = ProviderConnection(user_id=user.id, provider=provider)
        db.add(row)
    row.encrypted_secret = encrypt_secret(json.dumps(secret))
    row.account_label, row.meta, row.status, row.enabled = account_label, meta or {}, "connected", True
    db.flush()
    return row


def load_secret(conn: ProviderConnection) -> dict | None:
    raw = decrypt_secret(conn.encrypted_secret)
    return json.loads(raw) if raw else None


def get_connection(db: Session, user: User, provider: str) -> ProviderConnection | None:
    return db.scalar(select(ProviderConnection).where(ProviderConnection.user_id == user.id, ProviderConnection.provider == provider, ProviderConnection.enabled.is_(True)))


def platform_sender_ready(user: User) -> bool:
    """The operator's Resend account may be used only by accounts the operator listed."""
    s = get_settings()
    allowed = {e.strip().lower() for e in s.resend_allowed_users.split(",") if e.strip()}
    return bool(s.resend_api_key and "@" in s.resend_from) and user.email.lower() in allowed


def _platform_sent_today(db: Session) -> int:
    since = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(select(func.count()).select_from(EmailDraft).where(EmailDraft.provider == "resend", EmailDraft.status.in_(("SENT", "SENDING", "SEND_STATUS_UNKNOWN")), EmailDraft.approved_at >= since)) or 0


def build_provider(db: Session, user: User, name: str | None = None):
    """Return (provider_name, provider): the user's own Gmail or SMTP first, then the platform sender if allowed, or (None, None)."""
    o = container.overrides.get("email_provider")
    if o is not None:
        p = o(name) if callable(o) else o
        return (p.name, p) if p else (None, None)
    s = get_settings()
    for pname in ([name] if name else ["gmail", "smtp"]):
        conn = get_connection(db, user, pname)
        if not conn:
            continue
        sec = load_secret(conn)
        if not sec:
            continue
        if pname == "gmail" and s.google_client_id:
            return "gmail", GmailProvider(client_id=s.google_client_id, client_secret=s.google_client_secret, refresh_token=sec["refresh_token"], account=conn.account_label)
        if pname == "smtp":
            return "smtp", SmtpProvider(host=sec["host"], port=int(sec["port"]), username=sec["username"], app_password=sec["app_password"], from_name=sec.get("from_name", ""), use_tls=bool(sec.get("use_tls", True)))
    if name in (None, "resend") and platform_sender_ready(user):
        return "resend", ResendProvider(api_key=s.resend_api_key, sender=s.resend_from, client=container.get_http_client())
    return None, None


# ---------- validation ----------
def validate_recipient(addr: str) -> str:
    try:
        return validate_email(addr.strip(), check_deliverability=False).normalized
    except EmailNotValidError:
        raise SendError(422, "Enter a valid recipient email address.")


def sent_today(db: Session, user: User) -> int:
    since = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(select(func.count()).select_from(EmailDraft).where(EmailDraft.user_id == user.id, EmailDraft.status.in_(("SENT", "SEND_STATUS_UNKNOWN")), EmailDraft.sent_at >= since)) or 0


def daily_limit(db: Session, user: User) -> int:
    us = db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    return min(us.daily_email_limit if us else get_settings().max_emails_per_day, get_settings().max_emails_per_day * 4)


def _attachments(db: Session, user: User, items: list[dict]) -> list[Attachment]:
    from ..profile import get_or_create_profile

    out = []
    root = get_settings().generated_dir
    for it in items:
        model = ResumeVersion if it.get("type") == "resume" else CoverLetter if it.get("type") == "cover_letter" else None
        if model is None:
            raise SendError(422, "Unknown attachment type.")
        row = db.get(model, it.get("id", ""))
        if row is None or row.user_id != user.id:  # ownership enforced
            raise SendError(404, "An attachment was not found.")
        rel = row.pdf_path or row.docx_path
        if not rel:
            raise SendError(409, "An attached document has not been exported yet. Review and export it first.")
        p = storage_path(root, rel)
        if not rel.startswith(user.id + "/") or not p.is_file():
            raise SendError(404, "An attachment file is missing.")
        label = "resume" if it["type"] == "resume" else "cover-letter"
        who = re.sub(r"[^A-Za-z0-9]+", "-", get_or_create_profile(db, user).full_name).strip("-")
        label = f"{who}-{label}" if who else label
        out.append(Attachment(filename=f"{label}{p.suffix}", data=p.read_bytes(), mime="application/pdf" if p.suffix == ".pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))
    return out


# ---------- the send ----------
async def send_draft(db: Session, user: User, draft: EmailDraft, *, acknowledge_risk: bool = False, provider_name: str | None = None) -> EmailDraft:
    if draft.user_id != user.id:
        raise SendError(404, "Not found.")
    if draft.status in ("SENT", "SENDING", "SEND_STATUS_UNKNOWN"):
        raise SendError(409, "This email was already sent or is being sent. HireCheck will not send it twice.")
    if draft.status not in EDITABLE:
        raise SendError(409, f"This draft cannot be sent from its current state ({draft.status}).")
    to = validate_recipient(draft.recipient)
    if not draft.recipient_source.strip():
        raise SendError(422, "Say where this recipient address came from (for example, the company's careers page). HireCheck does not send to guessed addresses.")
    if not draft.subject.strip() or not draft.body.strip():
        raise SendError(422, "The subject and message cannot be empty.")
    if draft.opportunity_id:
        opp = db.get(Opportunity, draft.opportunity_id)
        run = latest_run(db, opp.id) if opp and opp.user_id == user.id else None
        if run and run.risk_level in ("high", "severe") and not acknowledge_risk:
            raise SendError(409, "This opportunity has serious risk signals. Review the verification report. If you still want to contact the sender, confirm that you understand the risk.")
    limit = daily_limit(db, user)
    if sent_today(db, user) >= limit:
        raise SendError(429, f"You have reached today's sending limit ({limit}). This limit protects your mailbox reputation; try again tomorrow.")
    pname, provider = build_provider(db, user, provider_name)
    if provider is None:
        raise SendError(409, "No sending account is connected. Connect Gmail or SMTP in Settings, or open this draft in your email app (it will stay marked as not sent).")
    if pname == "resend" and _platform_sent_today(db) >= get_settings().resend_daily_cap:
        raise SendError(429, "HireCheck's shared sending limit for today was reached. Connect your own mailbox in Settings, or try again tomorrow.")
    attachments = _attachments(db, user, draft.attachments or [])

    # Atomic once-only claim: only one request can move the draft into SENDING.
    key = uuid.uuid4().hex
    res = db.execute(update(EmailDraft).where(EmailDraft.id == draft.id, EmailDraft.user_id == user.id, EmailDraft.status.in_(EDITABLE)).values(status="SENDING", idempotency_key=key, approved_at=utcnow(), provider=pname, error=""))
    db.commit()
    if res.rowcount != 1:
        raise SendError(409, "This email was already sent or is being sent.")
    db.refresh(draft)

    from ..profile import get_or_create_profile

    profile = get_or_create_profile(db, user)
    result = await provider.send(OutgoingEmail(to=to, subject=draft.subject, body=draft.body, from_name=profile.full_name, reply_to=profile.email or user.email, idempotency_key=key, attachments=attachments))
    draft = db.get(EmailDraft, draft.id)
    if result.status == "SENT":
        draft.status, draft.sent_at, draft.provider_message_id = "SENT", utcnow(), result.message_id
    elif result.status == "UNKNOWN":
        draft.status, draft.sent_at, draft.error = "SEND_STATUS_UNKNOWN", utcnow(), result.error
    else:
        draft.status, draft.error = "FAILED", result.error  # draft stays editable and unsent
    from ...api.deps import audit

    audit(db, user, "email.send_attempt", "email_draft", draft.id, outcome=draft.status, provider=pname)
    db.commit()
    return draft
