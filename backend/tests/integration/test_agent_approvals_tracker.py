import asyncio
import json

import httpx
import pytest

from app.worker import process_one
from tests.helpers import FakeEmail, ats_client
from tests.integration.conftest import GOOD_TEXT, SCAM_TEXT, put_profile, world  # noqa: F401


def run_worker_until_idle():
    async def go():
        n = 0
        while await process_one():
            n += 1
        return n

    return asyncio.run(go())


def agent_setup(c, profile=None, **settings):
    put_profile(c, **({"preferred_locations": [], "work_modes": []} if profile is None else profile))
    c.post("/api/v1/discovery/sources", json={"kind": "greenhouse", "token": "acme", "label": "Acme Robotics"})
    c.post("/api/v1/discovery/sources", json={"kind": "lever", "token": "globex", "label": "Globex"})
    cfg = {"agent": {"roles": ["Intern"], "locations": [], "work_modes": [], "job_types": [], "min_match": 40, "min_credibility": 0, "min_coverage": 0, "max_opportunities": 10, "prepare_only": False, "use_search": False}}
    cfg["agent"].update(settings)
    assert c.put("/api/v1/settings", json=cfg).status_code == 200


def start_and_finish(c, **body):
    r = c.post("/api/v1/agent/runs", json=body)
    assert r.status_code == 201, r.text
    run_worker_until_idle()
    return c.get(f"/api/v1/agent/runs/{r.json()['id']}").json()


# ------------------------------- agent run -------------------------------
def test_agent_discovers_verifies_matches_prepares_and_queues_without_acting(user_client, world):
    fake = world["email_provider"] = FakeEmail()
    agent_setup(user_client)
    run = start_and_finish(user_client)
    assert run["status"] == "AWAITING_APPROVAL" and run["progress"] == 100
    steps = {i["title"]: [s["step"] for s in i["steps"]] for i in run["items"]}
    assert steps and all(s[:2] == ["discover", "verify"] for s in steps.values())
    prepared = [i for i in run["items"] if i["outcome"] in ("awaiting_approval", "prepared")]
    assert prepared and "prepare" in [s["step"] for s in prepared[0]["steps"]]
    # it proposes actions, it does not take them
    assert fake.sent == [] and user_client.get("/api/v1/outreach/drafts").json()["sent_today"] == 0
    pend = user_client.get("/api/v1/approvals").json()
    assert pend and all(a["status"] == "PENDING" for a in pend)
    apps = user_client.get("/api/v1/applications").json()["applications"]
    assert apps and not any(a["status"] in ("SUBMITTED", "USER_CONFIRMED_SUBMITTED") for a in apps)
    assert all(a["status"] == "AWAITING_APPROVAL" for a in apps if a["resume_version_id"])


def test_prepare_only_mode_builds_packs_but_proposes_nothing(user_client, world):
    agent_setup(user_client, prepare_only=True)
    run = start_and_finish(user_client)
    assert run["status"] == "COMPLETED" and user_client.get("/api/v1/approvals").json() == []
    apps = user_client.get("/api/v1/applications").json()["applications"]
    assert apps and all(a["status"] == "PREPARATION_READY" and a["resume_version_id"] and a["cover_letter_id"] for a in apps if a["status"] != "DISCOVERED")


def test_run_persists_and_survives_a_fresh_request_context(user_client, world):
    agent_setup(user_client)
    started = user_client.post("/api/v1/agent/runs", json={}).json()
    assert started["status"] == "PENDING"
    assert user_client.get(f"/api/v1/agent/runs/{started['id']}").json()["status"] == "PENDING"
    assert user_client.post("/api/v1/agent/runs", json={}).status_code == 409  # one active run at a time
    run_worker_until_idle()
    assert user_client.get("/api/v1/agent/runs").json()[0]["status"] == "AWAITING_APPROVAL"


def test_agent_respects_thresholds_and_the_users_own_preferences(user_client, world):
    agent_setup(user_client, min_match=99)
    run = start_and_finish(user_client)
    assert run["summary"]["excluded_low_match"] >= 1 and run["summary"]["prepared"] == 0
    assert user_client.get("/api/v1/approvals").json() == []


def test_agent_max_opportunities_is_honoured(user_client, world):
    agent_setup(user_client, max_opportunities=1)
    run = start_and_finish(user_client)
    assert len(run["items"]) == 1


def test_agent_needs_a_profile_and_says_so(user_client, world):
    user_client.put("/api/v1/profile", json={"full_name": "Asha Rao"})
    run = start_and_finish(user_client)
    assert run["status"] == "NEEDS_USER_INPUT" and "profile" in run["error"].lower()


def test_agent_with_no_sources_completes_honestly(user_client, world):
    put_profile(user_client)
    user_client.put("/api/v1/settings", json={"agent": {"use_search": False, "prepare_only": False}})
    run = start_and_finish(user_client)
    assert run["status"] == "COMPLETED" and "No opportunities" in run["summary"]["message"]


def test_cancel_before_start_prevents_any_work(user_client, world):
    agent_setup(user_client)
    r = user_client.post("/api/v1/agent/runs", json={}).json()
    assert user_client.post(f"/api/v1/agent/runs/{r['id']}/cancel").status_code == 200
    run_worker_until_idle()
    got = user_client.get(f"/api/v1/agent/runs/{r['id']}").json()
    assert got["status"] == "CANCELLED" and got["items"] == [] and user_client.get("/api/v1/approvals").json() == []
    assert user_client.post(f"/api/v1/agent/runs/{r['id']}/cancel").status_code == 409


def test_cancel_mid_run_stops_before_the_next_opportunity(user_client, world):
    from app.core.database import session_scope
    from app.models import AgentRun
    from app.services.agent import pipeline

    agent_setup(user_client)
    r = user_client.post("/api/v1/agent/runs", json={}).json()
    original = pipeline._process
    calls = {"n": 0}

    async def cancel_after_first(db, user, run, item, opp, cfg, counts):
        await original(db, user, run, item, opp, cfg, counts)
        db.commit()
        calls["n"] += 1
        if calls["n"] == 1:
            with session_scope() as s2:
                s2.get(AgentRun, run.id).cancel_requested = True

    pipeline._process = cancel_after_first
    try:
        run_worker_until_idle()
    finally:
        pipeline._process = original
    got = user_client.get(f"/api/v1/agent/runs/{r['id']}").json()
    assert got["status"] == "CANCELLED" and calls["n"] == 1 and "No further actions" in got["stage"]


def test_high_risk_and_insufficient_evidence_are_gated_out_of_preparation(user_client, world):
    from app.providers.ats.base import JobPosting

    put_profile(user_client)
    # a discovered scam-like posting (severe signals in the description) and a thin one
    scam = user_client.post("/api/v1/opportunities", json={"text": SCAM_TEXT}).json()
    thin = user_client.post("/api/v1/opportunities/manual", json={"company": "Nova Labs", "role": "Analyst"}).json()
    for o in (scam, thin):
        v = user_client.post(f"/api/v1/opportunities/{o['id']}/verify").json()
        assert v["automation_blocked"], o
        a = user_client.post("/api/v1/applications", json={"opportunity_id": o["id"]}).json()
        user_client.post(f"/api/v1/applications/{a['id']}/prepare")
        r = user_client.post(f"/api/v1/applications/{a['id']}/submit", json={})
        assert r.status_code == 409 and "Review the verification report" in r.json()["detail"]
    assert user_client.get("/api/v1/approvals").json() == []


def test_agent_run_excludes_a_risky_board_posting_and_keeps_it_for_manual_review(user_client, world):
    scam_job = {"id": 555, "title": "Data Entry Intern", "absolute_url": "https://boards.greenhouse.io/acme/jobs/555", "location": {"name": "Remote"}, "departments": [],
                "content": "&lt;p&gt;Pay Rs 1500 registration to UPI ID hr@ybl. Selection guaranteed. Share your OTP to start.&lt;/p&gt;"}

    def extra(req):
        if "boards-api.greenhouse.io/v1/boards/acme/jobs" in str(req.url) and "/jobs/" not in str(req.url).split("boards/acme")[1]:
            from tests.helpers import GH_JOBS

            return httpx.Response(200, json={"jobs": GH_JOBS["jobs"] + [scam_job]})
        return None

    world["ats_client"] = ats_client(extra)
    agent_setup(user_client, roles=["Intern"], min_match=0)
    run = start_and_finish(user_client)
    risky = [i for i in run["items"] if "Data Entry" in i["title"]]
    assert risky and risky[0]["outcome"] == "excluded_risk"
    assert [s["step"] for s in risky[0]["steps"]] == ["discover", "verify", "gate"]  # never matched or prepared
    apps = {a["role"]: a for a in user_client.get("/api/v1/applications").json()["applications"]}
    assert apps["Data Entry Intern"]["status"] == "HIGH_RISK" and not apps["Data Entry Intern"]["resume_version_id"]
    assert not any("Data Entry" in a["title"] for a in user_client.get("/api/v1/approvals").json())


# ------------------------------- approvals -------------------------------
def first_approval(c, kind):
    return next(a for a in c.get("/api/v1/approvals").json() if a["kind"] == kind)


def test_approval_shows_exact_action_details(user_client, world):
    world["email_provider"] = FakeEmail()
    agent_setup(user_client)
    start_and_finish(user_client)
    mail = first_approval(user_client, "SEND_EMAIL")
    p = mail["payload"]
    assert p["to"] and p["source"] and p["subject"] and p["body"] and "Resume" in " ".join(p["attachments"])
    handoff = first_approval(user_client, "OPEN_HANDOFF")
    assert handoff["payload"]["url"].startswith("https://") and handoff["payload"]["company"] and handoff["payload"]["role"]


def test_nothing_executes_until_approved_and_each_approval_is_single_use(user_client, world):
    fake = world["email_provider"] = FakeEmail()
    agent_setup(user_client)
    start_and_finish(user_client)
    assert fake.sent == []
    h = first_approval(user_client, "OPEN_HANDOFF")
    out = user_client.post(f"/api/v1/approvals/{h['id']}/approve", json={"acknowledge_risk": True}).json()
    assert out["status"] == "EXECUTED"
    assert user_client.post(f"/api/v1/approvals/{h['id']}/approve", json={}).status_code == 409
    assert user_client.post(f"/api/v1/approvals/{h['id']}/reject").status_code == 409


def test_handoff_is_handoff_ready_never_submitted_until_the_user_confirms(user_client, world):
    agent_setup(user_client)
    start_and_finish(user_client)
    h = first_approval(user_client, "OPEN_HANDOFF")
    user_client.post(f"/api/v1/approvals/{h['id']}/approve", json={"acknowledge_risk": True})
    a = user_client.get(f"/api/v1/applications/{h['application_id']}").json()
    assert a["status"] == "HANDOFF_READY" and a["submission_mode"] == "handoff" and a["applied_at"] is None and a["external_id"] == ""
    assert "still need to submit" in a["status_note"]
    done = user_client.post(f"/api/v1/applications/{a['id']}/confirm-submitted").json()
    assert done["status"] == "USER_CONFIRMED_SUBMITTED" and done["applied_at"] and done["followup_at"]
    assert any(e["event"] == "user_confirmed_submitted" for e in done["timeline"])


def test_approved_email_sends_through_the_provider_after_resume_review(user_client, world):
    fake = world["email_provider"] = FakeEmail()
    agent_setup(user_client)
    start_and_finish(user_client)
    m = first_approval(user_client, "SEND_EMAIL")
    # the attached resume is not reviewed/exported yet, so the send is refused and nothing goes out
    r = user_client.post(f"/api/v1/approvals/{m['id']}/approve", json={"acknowledge_risk": True})
    assert r.status_code == 409 and fake.sent == []
    assert user_client.get("/api/v1/approvals?status=FAILED").json()


def test_approved_email_with_reviewed_resume_is_sent_and_tracked(user_client, world):
    fake = world["email_provider"] = FakeEmail()
    agent_setup(user_client)
    start_and_finish(user_client)
    m = first_approval(user_client, "SEND_EMAIL")
    d = user_client.get(f"/api/v1/outreach/drafts/{m['email_draft_id']}").json()
    for att in d["attachments"]:
        if att["type"] == "resume":
            user_client.post(f"/api/v1/resumes/{att['id']}/review")
            user_client.post(f"/api/v1/resumes/{att['id']}/export")
        else:
            user_client.post(f"/api/v1/cover-letters/{att['id']}/approve")
    out = user_client.post(f"/api/v1/approvals/{m['id']}/approve", json={"acknowledge_risk": True})
    assert out.status_code == 200 and out.json()["status"] == "EXECUTED" and out.json()["result"]["email_status"] == "SENT"
    assert len(fake.sent) == 1 and len(fake.sent[0].attachments) == 2
    tl = user_client.get(f"/api/v1/applications/{m['application_id']}").json()["timeline"]
    assert any(e["event"] == "email_sent" for e in tl)


def test_rejecting_cancels_the_draft_and_restores_the_application(user_client, world):
    fake = world["email_provider"] = FakeEmail()
    agent_setup(user_client)
    start_and_finish(user_client)
    for a in user_client.get("/api/v1/approvals").json():
        assert user_client.post(f"/api/v1/approvals/{a['id']}/reject").json()["status"] == "REJECTED"
    assert fake.sent == [] and user_client.get("/api/v1/approvals").json() == []
    assert all(d["status"] in ("CANCELLED", "DRAFT") for d in user_client.get("/api/v1/outreach/drafts").json()["drafts"])
    assert not any(a["status"] == "AWAITING_APPROVAL" for a in user_client.get("/api/v1/applications").json()["applications"])


def test_gate_is_rechecked_at_execution_time(user_client, world):
    agent_setup(user_client)
    start_and_finish(user_client)
    h = first_approval(user_client, "OPEN_HANDOFF")
    # a later verification turns up severe signals; the pending approval must not go through
    user_client.patch(f"/api/v1/opportunities/{h['opportunity_id']}", json={"description": SCAM_TEXT})
    from app.core.database import session_scope
    from app.models import Opportunity

    with session_scope() as db:
        db.get(Opportunity, h["opportunity_id"]).raw_text = SCAM_TEXT
    user_client.post(f"/api/v1/opportunities/{h['opportunity_id']}/verify")
    r = user_client.post(f"/api/v1/approvals/{h['id']}/approve", json={})
    assert r.status_code == 409 and "Blocked" in r.json()["detail"]
    assert user_client.get(f"/api/v1/applications/{h['application_id']}").json()["status"] != "HANDOFF_READY"


# ------------------------------- authorised ATS submission -------------------------------
def _ready_application(c):
    """A Greenhouse posting with a reviewed, exported resume, ready for an authorised submission."""
    put_profile(c)
    o = c.post("/api/v1/opportunities/ingest-url", json={"url": "https://boards.greenhouse.io/acme/jobs/111"}).json()
    c.post(f"/api/v1/opportunities/{o['id']}/verify")
    a = c.post("/api/v1/applications", json={"opportunity_id": o["id"]}).json()
    pack = c.post(f"/api/v1/applications/{a['id']}/prepare").json()
    rid = pack["resume_version_id"]
    c.post(f"/api/v1/resumes/{rid}/review")
    c.post(f"/api/v1/resumes/{rid}/export")
    return o, a


def test_without_employer_credentials_the_action_is_a_handoff_not_an_api_submission(user_client, world):
    o, a = _ready_application(user_client)
    items = user_client.post(f"/api/v1/applications/{a['id']}/submit", json={"acknowledge_risk": True}).json()["approvals"]
    assert [i["kind"] for i in items if i["kind"] != "SEND_EMAIL"] == ["OPEN_HANDOFF"]


def test_authorised_submission_calls_the_provider_once_and_records_its_response(user_client, world):
    o, a = _ready_application(user_client)
    seen = []

    def post(req: httpx.Request):
        seen.append((str(req.url), req.headers.get("authorization", "")))
        return httpx.Response(200, json={"success": "application-7788"})

    world["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(post))
    user_client.put("/api/v1/ats/connections/greenhouse", json={"api_key": "employer-key-123456"})
    items = user_client.post(f"/api/v1/applications/{a['id']}/submit", json={"acknowledge_risk": True}).json()["approvals"]
    sub = next(i for i in items if i["kind"] == "SUBMIT_APPLICATION")
    assert sub["payload"]["provider"] == "greenhouse" and sub["payload"]["job_id"] == "111" and seen == []  # nothing yet
    out = user_client.post(f"/api/v1/approvals/{sub['id']}/approve", json={"acknowledge_risk": True}).json()
    assert out["status"] == "EXECUTED" and len(seen) == 1
    assert seen[0][0] == "https://boards-api.greenhouse.io/v1/boards/acme/jobs/111" and seen[0][1].startswith("Basic ")
    app = user_client.get(f"/api/v1/applications/{a['id']}").json()
    assert app["status"] == "SUBMITTED" and app["submission_mode"] == "api" and app["external_id"] == "application-7788" and app["applied_at"]
    assert app["provider_response"]["status"] == "SUBMITTED"
    other = user_client.post("/api/v1/opportunities/manual", json={"company": "Other Co", "role": "Analyst"}).json()
    b = user_client.post("/api/v1/applications", json={"opportunity_id": other["id"]}).json()
    assert user_client.patch(f"/api/v1/applications/{b['id']}", json={"status": "SUBMITTED"}).status_code == 422  # people cannot fake a provider result


@pytest.mark.parametrize("status,expect_app,expect_item", [(500, "NEEDS_REVIEW", "FAILED"), (401, "FAILED", "FAILED"), (422, "FAILED", "FAILED")])
def test_failed_or_unknown_submissions_are_never_marked_submitted_and_never_retried(user_client, world, status, expect_app, expect_item):
    o, a = _ready_application(user_client)
    calls = []
    world["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: (calls.append(1), httpx.Response(status, json={"error": "nope"}))[1]))
    user_client.put("/api/v1/ats/connections/greenhouse", json={"api_key": "employer-key-123456"})
    sub = next(i for i in user_client.post(f"/api/v1/applications/{a['id']}/submit", json={"acknowledge_risk": True}).json()["approvals"] if i["kind"] == "SUBMIT_APPLICATION")
    out = user_client.post(f"/api/v1/approvals/{sub['id']}/approve", json={"acknowledge_risk": True}).json()
    got = user_client.get(f"/api/v1/applications/{a['id']}").json()
    assert out["status"] == expect_item and got["status"] == expect_app and got["external_id"] == "" and got["applied_at"] is None
    assert len(calls) == 1  # no automatic retry of a non-idempotent POST


def test_submission_needs_a_reviewed_exported_resume(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities/ingest-url", json={"url": "https://boards.greenhouse.io/acme/jobs/111"}).json()
    user_client.post(f"/api/v1/opportunities/{o['id']}/verify")
    a = user_client.post("/api/v1/applications", json={"opportunity_id": o["id"]}).json()
    user_client.post(f"/api/v1/applications/{a['id']}/prepare")
    calls = []
    world["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: (calls.append(1), httpx.Response(200, json={}))[1]))
    user_client.put("/api/v1/ats/connections/greenhouse", json={"api_key": "employer-key-123456"})
    sub = next(i for i in user_client.post(f"/api/v1/applications/{a['id']}/submit", json={"acknowledge_risk": True}).json()["approvals"] if i["kind"] == "SUBMIT_APPLICATION")
    r = user_client.post(f"/api/v1/approvals/{sub['id']}/approve", json={"acknowledge_risk": True})
    assert r.status_code == 409 and calls == []


# ------------------------------- tracker -------------------------------
def test_tracker_crud_filters_duplicates_and_timeline(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
    user_client.post(f"/api/v1/opportunities/{o['id']}/verify")
    a = user_client.post("/api/v1/applications", json={"opportunity_id": o["id"]}).json()
    assert a["status"] == "DISCOVERED" and a["company"] == "Acme Robotics" and a["credibility_verdict"]
    dup = user_client.post("/api/v1/applications", json={"opportunity_id": o["id"]})
    assert dup.status_code == 409 and dup.json()["detail"]["application_id"] == a["id"]  # duplicate warning
    p = user_client.patch(f"/api/v1/applications/{a['id']}", json={"status": "INTERVIEW", "notes": "Round 1 on Monday", "followup_at": "2026-12-01T10:00:00Z"}).json()
    assert p["status"] == "INTERVIEW" and p["notes"] == "Round 1 on Monday" and p["timeline"][0]["event"] == "status_changed"
    assert len(user_client.get("/api/v1/applications?status=INTERVIEW").json()["applications"]) == 1
    assert user_client.get("/api/v1/applications?status=OFFER").json()["applications"] == []
    assert len(user_client.get("/api/v1/applications?q=acme").json()["applications"]) == 1
    assert user_client.patch(f"/api/v1/applications/{a['id']}", json={"status": "BOGUS"}).status_code == 422
    assert user_client.delete(f"/api/v1/applications/{a['id']}").status_code == 200


def test_system_controlled_statuses_cannot_be_set_by_hand(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
    a = user_client.post("/api/v1/applications", json={"opportunity_id": o["id"]}).json()
    for s in ("SUBMITTED", "HANDOFF_READY", "AWAITING_APPROVAL"):
        assert user_client.patch(f"/api/v1/applications/{a['id']}", json={"status": s}).status_code == 422
    assert user_client.patch(f"/api/v1/applications/{a['id']}", json={"status": "USER_CONFIRMED_SUBMITTED"}).json()["applied_at"]


def test_reminders_list_due_followups_and_flag_overdue(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
    a = user_client.post("/api/v1/applications", json={"opportunity_id": o["id"]}).json()
    user_client.patch(f"/api/v1/applications/{a['id']}", json={"followup_at": "2020-01-01T00:00:00Z"})
    r = user_client.get("/api/v1/applications/reminders").json()
    assert len(r) == 1 and r[0]["overdue"] is True
    user_client.patch(f"/api/v1/applications/{a['id']}", json={"clear_followup": True})
    assert user_client.get("/api/v1/applications/reminders").json() == []


def test_high_risk_opportunity_is_marked_high_risk_in_the_tracker(user_client, world):
    o = user_client.post("/api/v1/opportunities", json={"text": SCAM_TEXT}).json()
    user_client.post(f"/api/v1/opportunities/{o['id']}/verify")
    assert user_client.post("/api/v1/applications", json={"opportunity_id": o["id"]}).json()["status"] == "HIGH_RISK"


def test_agent_respects_each_users_location_and_work_mode_preferences(user_client, world):
    agent_setup(user_client, profile={"preferred_locations": ["Bengaluru"], "work_modes": ["onsite"]})
    run = start_and_finish(user_client)
    titles = [i["title"] for i in run["items"]]
    assert titles == ["Backend Engineer Intern at Acme Robotics"]  # the remote Lever role was not discovered for this user


# ------------------------------- single-process hosting -------------------------------
def test_in_process_worker_runs_the_agent_without_a_separate_worker(db_engine, world, monkeypatch):
    """RUN_WORKER_IN_PROCESS=true lets a single web service (e.g. a free host) run agent tasks itself."""
    import time

    from fastapi.testclient import TestClient

    from app.core import config
    from app.main import create_app
    from tests.conftest import H, register

    monkeypatch.setenv("RUN_WORKER_IN_PROCESS", "true")
    config.reset_settings_cache()
    try:
        world["email_provider"] = FakeEmail()
        with TestClient(create_app(), headers=H, base_url="http://127.0.0.1:3000") as c:
            register(c)
            agent_setup(c)
            r = c.post("/api/v1/agent/runs", json={})
            assert r.status_code == 201, r.text
            run = {}
            for _ in range(100):
                run = c.get(f"/api/v1/agent/runs/{r.json()['id']}").json()
                if run["status"] not in ("PENDING", "QUEUED", "RUNNING"):
                    break
                time.sleep(0.2)
            assert run["status"] == "AWAITING_APPROVAL", run
    finally:
        monkeypatch.delenv("RUN_WORKER_IN_PROCESS", raising=False)
        config.reset_settings_cache()
