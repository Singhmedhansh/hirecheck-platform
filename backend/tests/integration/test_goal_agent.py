"""The goal-driven agent: plans, adapts once, finds a published address, writes the email, and still sends nothing without approval."""
import json

from app.providers.llm.base import BaseProvider
from app.providers.llm.router import LLMRouter
from app.services.agent import planner
from app.services.agent.planner import Plan, clean, rule_plan
from tests.helpers import html_page, web
from tests.integration.conftest import put_profile
from tests.integration.test_agent_approvals_tracker import FakeEmail, first_approval, start_and_finish


class Brain(BaseProvider):
    """Answers by task: each value is the JSON for the prompt whose system text contains the key."""

    name, is_cloud, configured, default_model = "groq", True, True, "m"

    def __init__(self, **answers):
        super().__init__()
        self.answers, self.prompts = answers, []

    async def _complete(self, *, system, prompt, model, json_mode):
        for key, text in (("plan", "You plan a job search"), ("decide", "You run a job search agent"), ("email", "direct job application email"), ("resume", "You tighten resume bullets")):
            if text in system:
                self.prompts.append((key, prompt))
                a = self.answers.get(key, {})
                return json.dumps(a.pop(0) if isinstance(a, list) else a)
        return "{}"


def brain(world, **answers):
    b = Brain(**answers)
    world["router"] = LLMRouter({"groq": b}, ["groq"])
    return b


def boards(monkeypatch):
    monkeypatch.setattr(planner, "STARTER_BOARDS", planner.STARTER_BOARDS)
    monkeypatch.setitem(planner.STARTER_BOARDS, "acme", ("greenhouse", "acme", "Acme Robotics"))
    monkeypatch.setitem(planner.STARTER_BOARDS, "globex", ("lever", "globex", "Globex"))


PLAN = {"roles": ["Backend Engineer Intern"], "employers": ["acme"], "min_match": 15, "reason": "You want backend internships."}
STOP = {"stop": True, "reason": "You have enough to review."}


def allow_ai(c, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "allow_cloud_ai_for_personal_data", True)
    assert c.put("/api/v1/consents", json={"category": "profile", "granted": True}).status_code == 200


def test_plan_values_are_validated_and_rules_work_without_ai():
    p = clean(Plan(roles=["A"] * 9, employers=["stripe", "evil.example", "groww"], job_types=["hack"], min_match=0))
    assert p.roles == ["A"] and p.employers == ["stripe", "groww"] and p.job_types == [] and p.min_match == 15
    r = rule_plan("Find software engineer internships in Bangalore at Groww", [])
    assert r.roles == ["Software Engineer Intern"] and r.locations == ["Bangalore"] and r.employers == ["groww"] and r.job_types == ["internship"]


def test_agent_carries_a_goal_to_a_written_application_and_sends_only_after_approval(user_client, world, monkeypatch):
    boards(monkeypatch)
    put_profile(user_client)
    allow_ai(user_client, monkeypatch)
    fake = world["email_provider"] = FakeEmail()
    world["fetcher"] = web({"acme-robotics.example/": (200, "text/html", html_page("Acme Robotics", "Acme Robotics builds robots.")), "acme-robotics.example/careers": (200, "text/html", html_page("Careers at Acme Robotics", "Backend Engineer Intern - Bengaluru. Write to careers@acme-robotics.example"))})
    email = {"opening": "I am Asha Rao, applying for the Backend Engineer Intern role at Acme Robotics.", "fit": "In Campus Cab Pool I built REST APIs with FastAPI and PostgreSQL.", "closing": "My resume is attached. I would welcome a conversation."}
    b = brain(world, plan=PLAN, decide=STOP, email=email)
    run = start_and_finish(user_client, goal="Backend internships", use_ai=True)
    assert run["status"] == "AWAITING_APPROVAL" and fake.sent == []
    assert [d["title"] for d in run["summary"]["decisions"]] == ["Plan", "Done searching"] and run["summary"]["decisions"][0]["by"] == "ai:groq"
    assert "Asha" not in next(p for k, p in b.prompts if k == "plan")  # the planner never receives the profile
    m = first_approval(user_client, "SEND_EMAIL")
    assert m["payload"]["body"].startswith("Dear Hiring Team,\n\nI am Asha Rao, applying") and m["payload"]["written_by"] == "ai:groq"
    out = user_client.post(f"/api/v1/approvals/{m['id']}/approve", json={"confirmed_accurate": True, "acknowledge_risk": True})
    assert out.status_code == 200 and out.json()["status"] == "EXECUTED", out.text
    assert len(fake.sent) == 1 and len(fake.sent[0].attachments) == 2
    assert user_client.get(f"/api/v1/applications/{m['application_id']}").json()["status"] == "EMAILED"


def test_agent_changes_its_plan_when_the_first_search_finds_nothing(user_client, world, monkeypatch):
    boards(monkeypatch)
    put_profile(user_client)
    brain(world, plan={**PLAN, "roles": ["Astronaut"]}, decide={"stop": False, "roles": ["Intern"], "employers": ["globex", "acme"], "min_match": 15, "reason": "No astronaut roles, so I widened the search."})
    run = start_and_finish(user_client, goal="Find me an astronaut job")
    d = run["summary"]["decisions"]
    assert [x["title"] for x in d] == ["Plan", "Changed the plan"] and "widened" in d[1]["text"] and run["items"]


def test_ai_email_with_an_invented_claim_is_retried_then_replaced_by_the_template(user_client, world, monkeypatch):
    put_profile(user_client)
    allow_ai(user_client, monkeypatch)
    bad = {"opening": "I am Asha Rao.", "fit": "I have 7 years of experience with Kubernetes.", "closing": "My resume is attached."}
    b = brain(world, email=bad)
    o = user_client.post("/api/v1/opportunities/manual", json={"company": "Acme Robotics", "role": "Intern", "description": "Kubernetes and 7 years of experience needed."}).json()
    p = user_client.post("/api/v1/outreach/applications/prepare", json={"opportunity_id": o["id"], "use_ai": True}).json()
    assert p["draft"]["generated_by"] == "template" and "Kubernetes" not in p["draft"]["body"] and p["warnings"]
    assert [k for k, _ in b.prompts].count("email") == 2


def test_profile_never_reaches_the_ai_without_consent(user_client, world):
    put_profile(user_client)
    b = brain(world)
    o = user_client.post("/api/v1/opportunities/manual", json={"company": "Acme Robotics", "role": "Intern"}).json()
    p = user_client.post("/api/v1/outreach/applications/prepare", json={"opportunity_id": o["id"], "use_ai": True}).json()
    assert p["draft"]["generated_by"] == "template" and b.prompts == []


def test_ai_resume_summary_is_kept_only_when_supported(user_client, world, monkeypatch):
    put_profile(user_client)
    allow_ai(user_client, monkeypatch)
    brain(world, resume=[{"bullets": [], "summary": "Computer Science student who builds backend services with Python and FastAPI."}, {"bullets": [], "summary": "Senior engineer with 12 years at Google."}])
    r = user_client.post("/api/v1/resumes/generate", json={"use_ai": True}).json()
    assert r["content"]["summary"].startswith("Computer Science student") and r["generated_by"] == "template+groq"
    r = user_client.post("/api/v1/resumes/generate", json={"use_ai": True}).json()
    assert "Google" not in r["content"]["summary"] and any("AI summary was rejected" in w for w in r["warnings"])


def test_addresses_given_for_other_purposes_are_not_used_for_applications():
    from app.services.outreach.contacts import is_for_applications

    ad = "We are an equal opportunity employer. If you need an accommodation because of a disability, contact hr@acme.example. " + "x " * 200 + "Send your resume to jobs@acme.example."
    assert not is_for_applications("hr@acme.example", ad) and is_for_applications("jobs@acme.example", ad)


def test_goal_search_leaves_out_senior_roles_and_reports_every_board(user_client, world, monkeypatch):
    boards(monkeypatch)
    put_profile(user_client)
    brain(world, plan={**PLAN, "roles": ["Engineer", "Intern"], "employers": ["acme", "globex", "stripe"]}, decide=STOP)
    run = start_and_finish(user_client, goal="Engineering roles")
    assert run["items"] and not any("Senior" in i["title"] or "Manager" in i["title"] for i in run["items"])
    assert {s["source"]: s["status"] for s in run["summary"]["sources"]}["greenhouse:stripe"] == "error"


def test_starter_employers_are_listed_and_advice_pages_are_not_jobs(user_client, world):
    from app.providers.search.base import SearchResult, SearchRouter
    from tests.helpers import FakeSearch

    assert {"kind": "greenhouse", "token": "stripe", "label": "Stripe"} in user_client.get("/api/v1/discovery/starters").json()
    hits = [SearchResult(title=t, url=f"https://jobs.example.org/{n}", snippet="Python role in Pune", provider="fake") for n, t in enumerate(["How to become a software engineer", "Data Analyst at Globex"])]
    world["search"] = SearchRouter({"fake": FakeSearch(hits)}, ["fake"])
    r = user_client.post("/api/v1/jobs/discover", json={"keywords": ["Data Analyst"], "use_boards": False, "use_search": True}).json()
    assert len(r["opportunities"]) == 1
