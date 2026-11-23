from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.database import get_db
from ...models import ProviderConnection, ProviderEvent, User, UserSettings
from ...schemas.common import Message
from ...services import container
from ...services.account import delete_user_data, export_user_data
from ...services.intake.documents import ocr_available
from ..deps import audit, get_current_user

router = APIRouter(tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    s = get_settings()
    return {"status": "ok", "database": "ok", "env": s.app_env, "version": "1.0.0"}


class AgentSettingsIn(BaseModel):
    roles: list[str] = Field(default_factory=list, max_length=10)
    locations: list[str] = Field(default_factory=list, max_length=10)
    work_modes: list[str] = Field(default_factory=list, max_length=3)
    job_types: list[str] = Field(default_factory=list, max_length=5)
    min_match: float = Field(60, ge=0, le=100)
    min_credibility: float = Field(60, ge=0, le=100)
    min_coverage: float = Field(50, ge=0, le=100)
    max_opportunities: int = Field(10, ge=1, le=25)
    prepare_only: bool = True
    include_saved_sources: bool = True
    use_search: bool = True


class SettingsIn(BaseModel):
    agent: AgentSettingsIn | None = None
    daily_email_limit: int | None = Field(None, ge=1, le=20)


def get_user_settings(db: Session, user: User) -> UserSettings:
    s = db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    if s is None:
        s = UserSettings(user_id=user.id, agent_settings_json={})
        db.add(s)
        db.flush()
    return s


@router.get("/settings")
def get_settings_api(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_user_settings(db, user)
    p = get_settings()
    db.commit()
    return {
        "agent": {**AgentSettingsIn().model_dump(), **(s.agent_settings_json or {})},
        "daily_email_limit": min(s.daily_email_limit, p.max_emails_per_day * 4),
        # Approval gates are enforced on the server and cannot be switched off here.
        "locked": {"require_approval_to_send": True, "require_approval_to_submit": True},
        "max_opportunities_ceiling": p.max_agent_opportunities,
    }


@router.put("/settings")
def put_settings(body: SettingsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_user_settings(db, user)
    if body.agent is not None:
        data = body.agent.model_dump()
        data["max_opportunities"] = min(data["max_opportunities"], max(get_settings().max_agent_opportunities, 1) * 2)
        s.agent_settings_json = data
    if body.daily_email_limit is not None:
        s.daily_email_limit = body.daily_email_limit
    audit(db, user, "settings.updated", "settings", s.id)
    db.commit()
    return get_settings_api(user, db)


@router.get("/providers/status")
async def providers_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    llm = [h.__dict__ for h in await container.get_router(user.id).health()]
    search = container.get_search(user.id)
    ocr_ok, ocr_msg = ocr_available()
    conns = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id)).all()
    events = db.scalars(select(ProviderEvent).where(ProviderEvent.user_id == user.id).order_by(ProviderEvent.created_at.desc()).limit(25)).all()
    return {
        "llm": {"order": s.llm_order, "providers": llm, "cloud_for_personal_data": s.allow_cloud_ai_for_personal_data, "note": "AI keys are set once by the platform operator; you never need your own."},
        "search": {"order": s.search_order, "configured": {n: search.providers[n].configured for n in s.search_order if n in search.providers}},
        "ocr": {"available": ocr_ok, "message": ocr_msg},
        "email": {
            "gmail_oauth_configured": bool(s.google_client_id and s.google_client_secret),
            "connections": [{"provider": c.provider, "account": c.account_label, "status": c.status, "enabled": c.enabled} for c in conns],  # never the secret
        },
        "ats": {"public_boards": True, "submission_requires_employer_credentials": True},
        "recent_events": [{"kind": e.kind, "provider": e.provider, "task": e.task, "outcome": e.outcome, "detail": e.detail, "at": e.created_at} for e in events],
    }


@router.get("/data/export")
def export_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    payload = export_user_data(db, user)
    audit(db, user, "data.exported", "user", user.id)
    db.commit()
    return Response(
        content=json.dumps(payload, indent=2, default=str),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="hirecheck-export.json"'},
    )


class DeleteDataIn(BaseModel):
    confirm: str


@router.delete("/data", response_model=Message)
def delete_all_data(body: DeleteDataIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.confirm != "DELETE":
        raise HTTPException(400, 'Type "DELETE" to confirm.')
    delete_user_data(db, user, delete_account=False)
    user.onboarding_completed_at = None
    user.onboarding_step = 0
    audit(db, user, "data.deleted", "user", user.id)
    db.commit()
    return Message(message="All your HireCheck data was deleted. Your account is still active.")
