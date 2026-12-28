from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...models import AgentRun, AgentRunItem, BackgroundTask, User
from ...schemas.common import Message
from ...services.agent.pipeline import run_settings
from ...tasks.queue import enqueue
from ..deps import audit, get_current_user, owned, rate_limit

router = APIRouter(prefix="/agent", tags=["agent"])

ACTIVE = ("PENDING", "RUNNING")


def run_out(r: AgentRun, items: list[AgentRunItem] | None = None) -> dict:
    d = {"id": r.id, "status": r.status, "stage": r.stage, "progress": r.progress, "settings": r.settings, "summary": r.summary, "error": r.error, "cancel_requested": r.cancel_requested,
         "started_at": r.started_at, "completed_at": r.completed_at, "created_at": r.created_at}
    if items is not None:
        d["items"] = [{"id": i.id, "opportunity_id": i.opportunity_id, "title": i.title, "outcome": i.outcome, "steps": i.steps, "error": i.error} for i in items]
    return d


class RunIn(BaseModel):
    prepare_only: bool | None = None
    max_opportunities: int | None = Field(None, ge=1, le=25)
    goal: str | None = Field(None, max_length=400)
    use_ai: bool | None = None  # AI wording for the resume and email; also needs the user's consent


@router.post("/runs", status_code=201, dependencies=[Depends(rate_limit("agent_run", 6))])
def start_run(body: RunIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if db.scalar(select(AgentRun.id).where(AgentRun.user_id == user.id, AgentRun.status.in_(ACTIVE))):
        raise HTTPException(409, "An agent run is already in progress. Wait for it to finish or cancel it.")
    over = {k: v for k, v in body.model_dump().items() if v is not None}
    over["goal"] = (body.goal or "").strip()
    if over["goal"]:
        # With a goal the agent plans its own search and carries each match through to a proposal. Sending still needs approval.
        over = {"prepare_only": False, "use_search": False, "max_opportunities": 5, **over}
    cfg = run_settings(db, user, over)
    run = AgentRun(user_id=user.id, status="PENDING", settings=cfg, stage="Queued")
    db.add(run)
    db.flush()
    enqueue(db, "agent_run", {"run_id": run.id}, user_id=user.id)
    audit(db, user, "agent.started", "agent_run", run.id)
    db.commit()
    return run_out(run)


@router.get("/runs")
def list_runs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AgentRun).where(AgentRun.user_id == user.id).order_by(AgentRun.created_at.desc()).limit(20)).all()
    return [run_out(r) for r in rows]


@router.get("/runs/{rid}")
def get_run(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = owned(db, AgentRun, rid, user)
    items = db.scalars(select(AgentRunItem).where(AgentRunItem.run_id == r.id).order_by(AgentRunItem.created_at)).all()
    return run_out(r, items)


@router.post("/runs/{rid}/cancel", response_model=Message)
def cancel_run(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = owned(db, AgentRun, rid, user)
    if r.status not in ACTIVE:
        raise HTTPException(409, "This run has already finished.")
    r.cancel_requested = True
    if r.status == "PENDING":
        r.status, r.stage = "CANCELLED", "Cancelled before it started."
        for t in db.scalars(select(BackgroundTask).where(BackgroundTask.user_id == user.id, BackgroundTask.task_type == "agent_run", BackgroundTask.status == "queued")):
            if t.payload.get("run_id") == r.id:
                t.status = "cancelled"
    audit(db, user, "agent.cancel_requested", "agent_run", r.id)
    db.commit()
    return Message(message="Cancelling. No new external actions will be started.")
