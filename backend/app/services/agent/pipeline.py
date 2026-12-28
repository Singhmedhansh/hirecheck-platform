"""The application agent: discover -> verify -> gate -> match -> prepare -> queue for approval.

Given a goal, it also plans its own search and may change that plan once after seeing the results (see planner.py).
It PREPARES and PROPOSES. It never sends an email or submits an application: those run only in
`execute_approval`, after a person approves that specific action. Runs persist progress in SQLite, honour
cancellation between steps, and respect each user's own preferences and thresholds.
"""
from __future__ import annotations

import logging
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.database import session_scope
from ...models import AgentRun, AgentRunItem, Application, ApprovalItem, Opportunity, User, UserSettings
from ...models.base import utcnow
from .. import container
from ..applications.core import event, gate_reason, get_or_create_application, prepare_pack, propose_actions, refresh_scores
from ..discovery.service import Criteria, discover_jobs
from ..matching.engine import compute_match
from ..opportunities import latest_run, run_verification
from ..outreach.contacts import find_hiring_contacts
from ..outreach.drafts import compose_application
from ..profile import cloud_allowed, confirmed_facts, get_or_create_profile
from .planner import STARTER_BOARDS, Plan, decide_next, make_plan
from ...models import MatchRun

log = logging.getLogger(__name__)
SENIOR_GOAL = re.compile(r"\b(senior|staff|principal|lead|manager|director)\b", re.I)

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


def _stop_cancelled(run_id: str) -> None:
    with session_scope() as db:
        run = db.get(AgentRun, run_id)
        run.status, run.stage, run.completed_at = "CANCELLED", "Cancelled by you. No further actions were taken.", utcnow()


def _log_decision(run_id: str, title: str, text: str, by: str) -> None:
    """Every choice the agent makes is stored in plain words, so the user can see what it did and why."""
    with session_scope() as db:
        run = db.get(AgentRun, run_id)
        run.summary = {**run.summary, "decisions": [*run.summary.get("decisions", []), {"title": title, "text": text, "by": by, "at": utcnow().isoformat()}]}


def _apply_plan(run_id: str, cfg: dict, plan: Plan, by: str, title: str) -> None:
    cfg.update(roles=plan.roles, locations=plan.locations, job_types=plan.job_types, work_modes=plan.work_modes, employers=plan.employers, min_match=plan.min_match)
    names = ", ".join(STARTER_BOARDS[e][2] for e in plan.employers)
    where = f" in {plan.locations[0]}" if plan.locations else ""
    _log_decision(run_id, title, f"{plan.reason} Searching {names} for {', '.join(plan.roles)}{where}, with a minimum match of {plan.min_match}.".strip(), by)
    with session_scope() as db:
        db.get(AgentRun, run_id).settings = dict(cfg)


async def _discover(run_id: str, user_id: str, cfg: dict, seen: set[str], done: float) -> list[str]:
    with session_scope() as db:
        user, run = db.get(User, user_id), db.get(AgentRun, run_id)
        run.stage, run.progress = "Discovering opportunities", 8 + int(85 * done)
        db.commit()
        confirmed_skills = [s.name for s in get_or_create_profile(db, user).skills if s.confirmed][:8]
        crit = Criteria(keywords=cfg["roles"][:4], skills=[] if cfg.get("goal") else confirmed_skills, location=(cfg["locations"] or [""])[0], work_mode=(cfg["work_modes"] or [""])[0], job_type=(cfg["job_types"] or [""])[0],
                        use_boards=bool(cfg.get("include_saved_sources", True)) or bool(cfg.get("employers")), use_search=bool(cfg.get("use_search", True)), limit=cfg["max_opportunities"] * 2,
                        extra_boards=[STARTER_BOARDS[e] for e in cfg.get("employers") or []],
                        titles_first=bool(cfg.get("goal")), junior=bool(cfg.get("goal")) and not SENIOR_GOAL.search(str(cfg.get("goal"))))
        found = await discover_jobs(db, user, crit)
        profile = get_or_create_profile(db, user)
        fresh = [o for o in found.opportunities if o.id not in seen]
        intern = bool(cfg.get("goal")) and "internship" in (cfg["job_types"] or [])
        ranked = sorted(fresh, key=lambda o: (intern and "intern" not in o.role.lower(), -compute_match(profile, o).score))
        if cfg.get("goal"):  # a spread of employers is more useful than five roles at one
            per: dict[str, int] = {}
            ranked = [o for o in ranked if per.setdefault(o.company, 0) < 2 and not per.update({o.company: per[o.company] + 1})]
        ranked = ranked[: cfg["max_opportunities"]]
        for o in ranked:
            db.add(AgentRunItem(user_id=user_id, run_id=run_id, opportunity_id=o.id, title=f"{o.role} at {o.company}".strip(), steps=[{"step": "discover", "status": "ok", "detail": f"Found via {o.source_type}", "at": utcnow().isoformat()}]))
        prev = run.summary
        run.summary = {**prev, "sources": [*prev.get("sources", []), *found.sources], "notes": found.notes, "discovered": prev.get("discovered", 0) + len(fresh), "considered": prev.get("considered", 0) + len(ranked)}
        return [o.id for o in ranked]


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

        goal = str(cfg.get("goal") or "")
        if goal:
            with session_scope() as db:
                run = db.get(AgentRun, run_id)
                run.stage, run.progress = "Planning how to reach your goal", 5
            plan, by = await make_plan(goal, cfg["roles"], container.get_router(user_id))
            _apply_plan(run_id, cfg, plan, by, "Plan")

        counts = {"prepared": 0, "excluded_risk": 0, "excluded_low_match": 0, "failed": 0, "queued": 0, "needs_input": 0}
        seen: set[str] = set()
        rounds = 2 if goal else 1
        for rnd in range(rounds):
            ids = await _discover(run_id, user_id, cfg, seen, rnd / rounds)
            seen |= set(ids)
            total = len(ids)
            for n, oid in enumerate(ids):
                if _cancelled(run_id):
                    return _stop_cancelled(run_id)
                heartbeat()
                with session_scope() as db:
                    user, run = db.get(User, user_id), db.get(AgentRun, run_id)
                    run.progress = 10 + int(85 * (rnd + n / total) / rounds)
                    run.stage = f"Processing {n + 1} of {total}" + (f" (search {rnd + 1})" if rnd else "")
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
            if rnd + 1 < rounds:
                if _cancelled(run_id):
                    return _stop_cancelled(run_id)
                heartbeat()
                with session_scope() as db:
                    run = db.get(AgentRun, run_id)
                    run.stage = "Deciding what to do next"
                    results = [{"title": i.title, "outcome": i.outcome, "detail": i.steps[-1]["detail"] if i.steps else ""} for i in db.scalars(select(AgentRunItem).where(AgentRunItem.run_id == run_id))]
                decision, by = await decide_next(goal, cfg, results, counts["prepared"], container.get_router(user_id))
                if decision.stop:
                    _log_decision(run_id, "Done searching", decision.reason, by)
                    break
                _apply_plan(run_id, cfg, decision, by, "Changed the plan")

        if not seen:
            with session_scope() as db:
                run = db.get(AgentRun, run_id)
                run.status, run.stage, run.progress, run.completed_at = "COMPLETED", "Nothing to process", 100, utcnow()
                run.summary = {**run.summary, "message": "No opportunities matched. Add employer job boards or adjust your preferences, then run again."}
            return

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
    allow = cloud_allowed(db, user, "profile")
    use_ai = bool(cfg.get("use_ai")) and allow
    db.commit()
    pack = await prepare_pack(db, user, opp, use_ai=use_ai, allow_cloud=allow)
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
    email = None
    if cfg.get("goal"):
        db.commit()
        contacts = [c for c in await find_hiring_contacts(opp, container.get_fetcher(), container.get_search(user.id)) if c.kind != "unconfirmed"]
        written = {i.payload.get("to") for i in db.scalars(select(ApprovalItem).where(ApprovalItem.agent_run_id == run.id, ApprovalItem.kind == "SEND_EMAIL"))}
        if contacts and contacts[0].email in written:
            _step(item, "contact", "skipped", f"One email to {contacts[0].email} is already waiting, so this role uses the official application page instead.")
        elif contacts:
            facts = confirmed_facts(get_or_create_profile(db, user))
            job = {"role": opp.role, "company": opp.company, "recruiter_name": opp.recruiter_name, "required_skills": opp.required_skills, "preferred_skills": opp.preferred_skills, "description": opp.description or opp.raw_text}
            subject, body, _, by, _ = await compose_application(facts, job, container.get_router(user.id), use_ai=use_ai, allow_cloud=allow)
            email = {"to": contacts[0].email, "source": contacts[0].source, "subject": subject, "body": body, "by": by}
            _step(item, "contact", "ok", f"Found {contacts[0].email}. {contacts[0].source}. Email written.")
        else:
            _step(item, "contact", "none", "The employer publishes no hiring address, so this one goes through its official application page.")
    proposed = propose_actions(db, user, opp, app, run_id=run.id, email=email, use_listing_email=not cfg.get("goal"))
    if proposed:
        item.outcome = "awaiting_approval"
        counts["queued"] += len(proposed)
        _step(item, "propose", "ok", "Queued for your approval: " + ", ".join(p.kind.replace("_", " ").lower() for p in proposed))
