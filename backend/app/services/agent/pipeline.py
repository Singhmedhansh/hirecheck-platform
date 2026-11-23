"""The application agent: discover -> verify -> gate -> match -> prepare -> queue for approval.

It PREPARES and PROPOSES. It never sends an email or submits an application: those run only in
`execute_approval`, after a person approves that specific action. Runs persist progress in SQLite, honour
cancellation between steps, and respect each user's own preferences and thresholds.
"""
from __future__ import annotations

import logging
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.database import session_scope
from ...models import AgentRun, AgentRunItem, Application, Opportunity, User, UserSettings
from ...models.base import utcnow
from ..applications.core import event, gate_reason, get_or_create_application, prepare_pack, propose_actions, refresh_scores
from ..discovery.service import Criteria, discover_jobs
from ..matching.engine import compute_match
from ..opportunities import latest_run, run_verification
from ..profile import cloud_allowed, get_or_create_profile
from ...models import MatchRun

log = logging.getLogger(__name__)

DEFAULTS = {"roles": [], "locations": [], "work_modes": [], "job_types": [], "min_match": 60, "min_credibility": 60, "min_coverage": 50, "max_opportunities": 10, "prepare_only": True, "include_saved_sources": True, "use_search": True}


def run_settings(db: Session, user: User, overrides: dict | None = None) -> dict:
    us = db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    cfg = {**DEFAULTS, **((us.agent_settings_json if us else {}) or {}), **(overrides or {})}
    profile = get_or_create_profile(db, user)
    # fall back to profile preferences when the agent settings leave them empty
    cfg["roles"] = cfg["roles"] or list(profile.target_roles or [])
    cfg["locations"] = cfg["locations"] or list(profile.preferred_locations or [])
    cfg["work_modes"] = cfg["work_modes"] or list(profile.work_modes or [])
    cfg["job_types"] = cfg["job_types"] or list(profile.job_types or [])
    cfg["max_opportunities"] = max(1, min(int(cfg["max_opportunities"]), get_settings().max_agent_opportunities * 2))
    return cfg


def _step(item: AgentRunItem, step: str, status: str, detail: str = "") -> None:
    item.steps = [*item.steps, {"step": step, "status": status, "detail": detail, "at": utcnow().isoformat()}]


def _cancelled(run_id: str) -> bool:
    with session_scope() as db:
        r = db.get(AgentRun, run_id)
        return bool(r and r.cancel_requested)


async def run_agent(run_id: str, heartbeat=lambda: None) -> None:
    """Execute one run. Each unit of work commits, so refreshing the browser or restarting loses nothing."""
    with session_scope() as db:
        run = db.get(AgentRun, run_id)
        if run is None or run.status in ("CANCELLED", "COMPLETED"):
            return
        run.status, run.started_at, run.stage, run.progress = "RUNNING", run.started_at or utcnow(), "Loading your profile", 2
        user_id, cfg = run.user_id, dict(run.settings)

    try:
        with session_scope() as db:
            user = db.get(User, user_id)
            profile = get_or_create_profile(db, user)
            run = db.get(AgentRun, run_id)
            if not profile.full_name or not (profile.skills or profile.projects or profile.experiences):
                run.status, run.stage = "NEEDS_USER_INPUT", "Your profile needs more detail"
                run.error = "Add your name and at least some skills, projects or experience to your profile, then run the agent again."
                run.completed_at = utcnow()
                return

        # ---------- discover ----------
        with session_scope() as db:
            user, run = db.get(User, user_id), db.get(AgentRun, run_id)
            run.stage, run.progress = "Discovering opportunities", 8
            db.commit()
            confirmed_skills = [s.name for s in get_or_create_profile(db, user).skills if s.confirmed][:8]
            crit = Criteria(keywords=cfg["roles"][:4], skills=confirmed_skills, location=(cfg["locations"] or [""])[0], work_mode=(cfg["work_modes"] or [""])[0], job_type=(cfg["job_types"] or [""])[0],
                            use_boards=bool(cfg.get("include_saved_sources", True)), use_search=bool(cfg.get("use_search", True)), limit=cfg["max_opportunities"] * 2)
            found = await discover_jobs(db, user, crit)
            profile = get_or_create_profile(db, user)
            ranked = sorted(found.opportunities, key=lambda o: -compute_match(profile, o).score)[: cfg["max_opportunities"]]
            ids = [o.id for o in ranked]
            run.summary = {"sources": found.sources, "notes": found.notes, "discovered": len(found.opportunities), "considered": len(ids)}
            for o in ranked:
                db.add(AgentRunItem(user_id=user_id, run_id=run_id, opportunity_id=o.id, title=f"{o.role} at {o.company}".strip(), steps=[{"step": "discover", "status": "ok", "detail": f"Found via {o.source_type}", "at": utcnow().isoformat()}]))
            if not ids:
                run.status, run.stage, run.progress, run.completed_at = "COMPLETED", "Nothing to process", 100, utcnow()
                run.summary = {**run.summary, "message": "No opportunities matched. Add employer job boards or adjust your preferences, then run again."}
                return

        counts = {"prepared": 0, "excluded_risk": 0, "excluded_low_match": 0, "failed": 0, "queued": 0, "needs_input": 0}
        total = len(ids)
        for n, oid in enumerate(ids):
            if _cancelled(run_id):
                with session_scope() as db:
                    run = db.get(AgentRun, run_id)
                    run.status, run.stage, run.completed_at = "CANCELLED", "Cancelled by you. No further actions were taken.", utcnow()
                return
            heartbeat()
            with session_scope() as db:
                user, run = db.get(User, user_id), db.get(AgentRun, run_id)
                run.progress = 10 + int(85 * n / total)
                run.stage = f"Processing {n + 1} of {total}"
                db.commit()  # release the write lock before any network call so the API (e.g. Cancel) is never blocked
                item = db.scalar(select(AgentRunItem).where(AgentRunItem.run_id == run_id, AgentRunItem.opportunity_id == oid))
                opp = db.get(Opportunity, oid)
                try:
                    await _process(db, user, run, item, opp, cfg, counts)
                except Exception as e:  # one bad opportunity must not sink the run
                    log.exception("agent item failed")
                    item.outcome, item.error = "failed", "Something went wrong while processing this opportunity."
                    _step(item, "error", "failed", type(e).__name__)
                    counts["failed"] += 1

        with session_scope() as db:
            run = db.get(AgentRun, run_id)
            run.summary = {**run.summary, **counts}
            run.progress, run.completed_at = 100, utcnow()
            run.status = "AWAITING_APPROVAL" if counts["queued"] else ("PARTIAL" if counts["failed"] else "COMPLETED")
            run.stage = {"AWAITING_APPROVAL": "Waiting for your approval", "PARTIAL": "Finished with some errors", "COMPLETED": "Finished"}[run.status]
    except Exception:
        log.exception("agent run failed")
        with session_scope() as db:
            run = db.get(AgentRun, run_id)
            run.status, run.error, run.completed_at = "FAILED", "The run stopped because of an unexpected error. Your data is unchanged and nothing was sent.", utcnow()


async def _process(db: Session, user: User, run: AgentRun, item: AgentRunItem, opp: Opportunity, cfg: dict, counts: dict) -> None:
    app, _ = get_or_create_application(db, user, opp, "VERIFYING")
    db.commit()  # no write lock may be held while verification talks to the network
    # ----- verify -----
    vr = await run_verification(db, user, opp)
    _step(item, "verify", "ok", f"{vr.verdict} (coverage {vr.coverage_done}/{vr.coverage_total})")
    refresh_scores(db, app)
    reason = gate_reason(db, user, opp)
    if reason:
        item.outcome = "excluded_risk"
        app.status = "HIGH_RISK" if vr.risk_level in ("high", "severe") else "NEEDS_REVIEW"
        _step(item, "gate", "excluded", reason + " Left in your manual-review list; nothing was prepared.")
        event(db, user.id, app.id, "excluded_by_gate", reason, "agent")
        counts["excluded_risk"] += 1
        return
    # ----- match -----
    res = compute_match(get_or_create_profile(db, user), opp)
    db.add(MatchRun(user_id=user.id, opportunity_id=opp.id, profile_id=get_or_create_profile(db, user).id, score=res.score, breakdown=res.breakdown, unknowns=res.unknowns, skill_gap=res.skill_gap, eligibility_questions=res.eligibility_questions))
    db.flush()
    refresh_scores(db, app)
    _step(item, "match", "ok", f"Match {res.score:.0f}/100")
    if res.score < float(cfg["min_match"]):
        item.outcome = "excluded_low_match"
        app.status = "DISCOVERED"
        _step(item, "threshold", "excluded", f"Below your minimum match of {cfg['min_match']}.")
        counts["excluded_low_match"] += 1
        return
    app.status = "MATCHED"
    # ----- eligibility -----
    if res.eligibility_questions:
        _step(item, "eligibility", "needs_input", f"{len(res.eligibility_questions)} question(s) need your confirmation before applying.")
        counts["needs_input"] += 1
    # ----- prepare -----
    pack = await prepare_pack(db, user, opp, allow_cloud=cloud_allowed(db, user, "profile"))
    app.resume_version_id, app.cover_letter_id, app.answers = pack["resume_version_id"], pack["cover_letter_id"], pack["answers"]
    app.status = "PREPARATION_READY"
    item.outcome = "prepared"
    counts["prepared"] += 1
    _step(item, "prepare", "ok", "Resume, cover letter and answer sheet prepared. The resume needs your review before export.")
    event(db, user.id, app.id, "prepared_by_agent", f"Match {res.score:.0f}, credibility {vr.verdict}", "agent")
    # ----- propose (never execute) -----
    if cfg.get("prepare_only", True):
        _step(item, "propose", "skipped", "Prepare-only mode: no sends or submissions were proposed.")
        return
    proposed = propose_actions(db, user, opp, app, run_id=run.id)
    if proposed:
        item.outcome = "awaiting_approval"
        counts["queued"] += len(proposed)
        _step(item, "propose", "ok", "Queued for your approval: " + ", ".join(p.kind.replace("_", " ").lower() for p in proposed))
