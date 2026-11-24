import asyncio
import io
import json

import fitz
import httpx
import pytest
from docx import Document

from app.providers.email.base import SendResult
from app.providers.llm.router import LLMRouter
from app.services import container
from tests.helpers import FakeEmail, ScriptedProvider, nosleep
from tests.integration.conftest import GOOD_TEXT, SCAM_TEXT, put_profile, world  # noqa: F401


def setup_job(c, text=GOOD_TEXT, verify=True):
    put_profile(c)
    o = c.post("/api/v1/opportunities", json={"text": text}).json()
    if verify:
        c.post(f"/api/v1/opportunities/{o['id']}/verify")
    return o


# ------------------------------- Resume Studio -------------------------------
def test_resume_uses_confirmed_facts_only_and_orders_by_relevance(user_client, world):
    put_profile(user_client, skills=[{"name": "Python"}, {"name": "SQL"}, {"name": "Adobe Photoshop"}, {"name": "Rust", "confirmed": False, "provenance": "resume_extracted"}])
    o = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
    r = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).json()
    skills = [s for g in r["content"]["skills"] for s in g["items"]]
    assert "Rust" not in skills and skills.index("Python") < skills.index("Adobe Photoshop")  # job-relevant first
    assert any("unconfirmed" in w for w in r["warnings"])
    assert r["generated_by"] == "template" and r["source_facts"]
    assert r["factual_reviewed"] is False


def test_job_skills_missing_from_profile_are_flagged_never_inserted(user_client, world):
    put_profile(user_client)
    o = user_client.post("/api/v1/opportunities", json={"text": "Globex is hiring a Platform Intern\nRequirements:\n- Python\n- Kubernetes\n- Terraform\nLocation: Pune\nSelection: interview"}).json()
    r = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).json()
    text = json.dumps(r["content"])
    assert "Kubernetes" not in text and "Terraform" not in text
    assert any("Kubernetes" in w and "NOT added" in w for w in r["warnings"])


def test_every_bullet_traces_to_a_source_fact(user_client, world):
    o = setup_job(user_client)
    r = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).json()
    fact_ids = {f["id"] for f in r["source_facts"]}
    for sec in ("experience", "projects"):
        for e in r["content"][sec]:
            assert e["id"] in fact_ids
            assert all(b["fact_id"] == e["id"] and b["text"] == b["original"] for b in e["bullets"])
    originals = {b for e in put_profile(user_client)["projects"] for b in e["bullets"]}
    assert {b["text"] for e in r["content"]["projects"] for b in e["bullets"]} <= originals


def test_ai_rewrite_that_invents_numbers_or_skills_is_rejected(user_client, world, monkeypatch):
    from app.core import config

    monkeypatch.setenv("ALLOW_CLOUD_AI_FOR_PERSONAL_DATA", "true")
    config.reset_settings_cache()
    try:
        prof = put_profile(user_client)
        o = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
        user_client.put("/api/v1/consents", json={"category": "profile", "granted": True})
        proj = prof["projects"][0]
        exp = prof["experiences"][0]
        reply = {"bullets": [
            {"id": f"{proj['id']}#0", "text": "Built REST APIs with FastAPI and PostgreSQL for 3 user roles, improving latency by 90% using Kubernetes"},  # invented number + skill
            {"id": f"{proj['id']}#1", "text": "Authored unit tests with pytest"},  # legitimate tightening
            {"id": f"{exp['id']}#0", "text": "Resolved 12 bugs in a Python service"},  # legitimate
        ]}
        world["router"] = LLMRouter({"gemini": ScriptedProvider("gemini", [json.dumps(reply)], cloud=True)}, ["gemini"], sleep=nosleep)
        r = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"], "use_ai": True}).json()
        texts = [b["text"] for e in r["content"]["projects"] + r["content"]["experience"] for b in e["bullets"]]
        assert not any("90%" in t or "Kubernetes" in t for t in texts)
        assert "Built REST APIs with FastAPI and PostgreSQL for 3 user roles" in texts  # original kept
        assert "Authored unit tests with pytest" in texts and "Resolved 12 bugs in a Python service" in texts
        assert any("rejected" in w for w in r["warnings"]) and r["generated_by"].startswith("template+")
    finally:
        monkeypatch.delenv("ALLOW_CLOUD_AI_FOR_PERSONAL_DATA")
        config.reset_settings_cache()


def test_ai_is_not_used_for_the_resume_without_consent(user_client, world):
    cloud = ScriptedProvider("gemini", ['{"bullets": []}'], cloud=True)
    world["router"] = LLMRouter({"gemini": cloud}, ["gemini"], sleep=nosleep)
    o = setup_job(user_client)
    # Verifying the job ad may call the model (a job ad is public text). The resume holds personal data, so it must not.
    before = cloud.calls
    r = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"], "use_ai": True}).json()
    assert cloud.calls == before and r["generated_by"] == "template"


def test_export_requires_factual_review_and_produces_valid_files(user_client, world):
    o = setup_job(user_client)
    r = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).json()
    assert user_client.post(f"/api/v1/resumes/{r['id']}/export").status_code == 409
    assert user_client.get(f"/api/v1/resumes/{r['id']}/download?format=pdf").status_code == 404  # nothing exported yet
    user_client.post(f"/api/v1/resumes/{r['id']}/review")
    ex = user_client.post(f"/api/v1/resumes/{r['id']}/export").json()
    assert ex["has_docx"] and ex["has_pdf"]
    pdf = user_client.get(f"/api/v1/resumes/{r['id']}/download?format=pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    doc = fitz.open(stream=pdf.content, filetype="pdf")
    text = "".join(p.get_text() for p in doc)
    assert "Asha Rao" in text and "Python" in text and "Campus Cab Pool" in text and "RV College of Engineering" in text  # selectable, extractable text
    assert "EXPERIENCE" in text and "EDUCATION" in text and "SKILLS" in text  # conventional headings
    d = Document(io.BytesIO(user_client.get(f"/api/v1/resumes/{r['id']}/download?format=docx").content))
    body = "\n".join(p.text for p in d.paragraphs)
    assert "Asha Rao" in body and "Built REST APIs with FastAPI" in body and len(d.tables) == 0  # single column, no tables


def test_editing_a_resume_invalidates_review_and_exports(user_client, world):
    o = setup_job(user_client)
    r = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).json()
    user_client.post(f"/api/v1/resumes/{r['id']}/review")
    user_client.post(f"/api/v1/resumes/{r['id']}/export")
    content = r["content"]
    content["summary"] = "Edited by me."
    e = user_client.put(f"/api/v1/resumes/{r['id']}", json={"content": content}).json()
    assert e["factual_reviewed"] is False and e["has_pdf"] is False
    assert user_client.put(f"/api/v1/resumes/{r['id']}", json={"content": {"header": {}}}).status_code == 422


def test_versions_are_immutable_records_linked_to_the_opportunity(user_client, world):
    o = setup_job(user_client)
    a = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).json()
    b = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).json()
    assert (a["version"], b["version"]) == (1, 2) and a["id"] != b["id"]
    listed = user_client.get(f"/api/v1/resumes?opportunity_id={o['id']}").json()
    assert {x["id"] for x in listed} == {a["id"], b["id"]} and all(x["opportunity_id"] == o["id"] for x in listed)


def test_resume_needs_a_name(user_client, world):
    o = user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()
    user_client.put("/api/v1/profile", json={"full_name": ""})
    assert user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).status_code == 422


def test_cover_letter_template_is_truthful_editable_and_exportable(user_client, world):
    o = setup_job(user_client)
    c = user_client.post("/api/v1/cover-letters/generate", json={"opportunity_id": o["id"], "tone": "warm"}).json()
    txt = c["content"]
    assert "Backend Engineer Intern" in txt and "Acme Robotics" in txt and "Asha Rao" in txt and "RV College of Engineering" in txt
    assert "Kubernetes" not in txt and "passionate" not in txt.lower()
    assert user_client.post("/api/v1/cover-letters/generate", json={"opportunity_id": o["id"], "tone": "angry"}).status_code == 422
    edited = user_client.put(f"/api/v1/cover-letters/{c['id']}", json={"content": txt + "\n\nP.S. Available from June."}).json()
    assert edited["approved_at"] is None
    ok = user_client.post(f"/api/v1/cover-letters/{c['id']}/approve").json()
    pdf = user_client.get(f"/api/v1/cover-letters/{c['id']}/download?format=pdf")
    assert ok["has_pdf"] and "Available from June" in "".join(p.get_text() for p in fitz.open(stream=pdf.content, filetype="pdf"))


# ------------------------------- Recruiter outreach -------------------------------
def draft(c, o, **over):
    body = {"opportunity_id": o["id"], "recipient": "talent@acme-robotics.example", "recipient_source": "Recruiter address in the job listing", **over}
    r = c.post("/api/v1/outreach/draft", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_draft_is_personalised_from_facts_and_nothing_is_sent(user_client, world):
    o = setup_job(user_client)
    fake = world["email_provider"] = FakeEmail()
    d = draft(user_client, o)
    assert d["status"] == "DRAFT" and d["status_note"] == "Draft. Nothing has been sent."
    assert "Backend Engineer Intern" in d["subject"] and "Asha Rao" in d["body"] and "Python" in d["body"]
    assert fake.sent == []


def test_recipients_are_never_guessed(user_client, world):
    o = setup_job(user_client)
    d = draft(user_client, o, recipient="", recipient_source="")
    assert d["recipient"] == ""  # no pattern-guessed address was filled in
    r = user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={})
    assert r.status_code in (409, 422)
    assert user_client.post("/api/v1/outreach/draft", json={"opportunity_id": o["id"], "recipient": "x@y.example", "recipient_source": ""}).status_code == 422
    assert user_client.post("/api/v1/outreach/draft", json={"opportunity_id": o["id"], "recipient": "not-an-email", "recipient_source": "x"}).status_code == 422


def test_mailto_is_never_reported_as_sent(user_client, world):
    o = setup_job(user_client)
    d = draft(user_client, o)
    m = user_client.post(f"/api/v1/outreach/drafts/{d['id']}/mailto").json()
    assert m["url"].startswith("mailto:talent%40acme-robotics.example?subject=") and m["status"] == "DRAFT_OPENED_NOT_SENT"
    got = user_client.get(f"/api/v1/outreach/drafts/{d['id']}").json()
    assert got["status"] == "DRAFT_OPENED_NOT_SENT" and "Not sent" in got["status_note"] and got["sent_at"] is None


def test_send_needs_a_connected_account_and_explains_the_alternative(user_client, world):
    o = setup_job(user_client)
    d = draft(user_client, o)
    r = user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={})
    assert r.status_code == 409 and "mailto" in r.json()["detail"].lower() or "open this draft" in r.json()["detail"].lower()
    assert user_client.get(f"/api/v1/outreach/drafts/{d['id']}").json()["status"] == "DRAFT"


def test_approved_send_goes_out_once_and_records_the_provider_id(user_client, world):
    o = setup_job(user_client)
    fake = world["email_provider"] = FakeEmail()
    d = draft(user_client, o)
    s = user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).json()
    assert s["status"] == "SENT" and s["sent_at"] and len(fake.sent) == 1
    assert fake.sent[0].to == "talent@acme-robotics.example" and fake.sent[0].subject == d["subject"]
    again = user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={})
    assert again.status_code == 409 and len(fake.sent) == 1  # duplicate protection
    assert user_client.put(f"/api/v1/outreach/drafts/{d['id']}", json={"subject": "changed"}).status_code == 409
    assert user_client.delete(f"/api/v1/outreach/drafts/{d['id']}").status_code == 409


def test_concurrent_double_click_sends_exactly_once(user_client, world):
    """Two simultaneous approvals race; the atomic claim lets only one through."""
    from fastapi.testclient import TestClient
    from tests.conftest import H
    from app.main import create_app
    import threading

    o = setup_job(user_client)
    fake = world["email_provider"] = FakeEmail(delay=0.3)
    d = draft(user_client, o)
    cookies = dict(user_client.cookies)
    results = []

    def go():
        c = TestClient(create_app(), headers=H, base_url="http://127.0.0.1:3000", cookies=cookies)
        results.append(c.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).status_code)

    ts = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(results) == [200, 409] and len(fake.sent) == 1


def test_failed_send_keeps_an_editable_unsent_draft(user_client, world):
    o = setup_job(user_client)
    fake = world["email_provider"] = FakeEmail(["FAILED"])
    d = draft(user_client, o)
    s = user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).json()
    assert s["status"] == "FAILED" and s["error"] and s["sent_at"] is None and "Not sent" in s["status_note"]
    assert user_client.put(f"/api/v1/outreach/drafts/{d['id']}", json={"subject": "Retry subject"}).json()["status"] == "DRAFT"
    assert user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).json()["status"] == "SENT"


def test_timeout_is_unknown_not_sent_and_can_be_reconciled(user_client, world):
    o = setup_job(user_client)
    world["email_provider"] = FakeEmail(["UNKNOWN"])
    d = draft(user_client, o)
    s = user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).json()
    assert s["status"] == "SEND_STATUS_UNKNOWN" and "Check your Sent folder" in s["status_note"]
    assert user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).status_code == 409  # never auto-resend
    assert user_client.post(f"/api/v1/outreach/drafts/{d['id']}/reconcile", json={"outcome": "not_sent"}).json()["status"] == "FAILED"


def test_daily_limit_is_enforced_on_the_server(user_client, world):
    o = setup_job(user_client)
    fake = world["email_provider"] = FakeEmail()
    for i in range(5):
        d = draft(user_client, o, recipient=f"r{i}@acme-robotics.example")
        assert user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).json()["status"] == "SENT"
    d6 = draft(user_client, o, recipient="r6@acme-robotics.example")
    r = user_client.post(f"/api/v1/outreach/drafts/{d6['id']}/approve-and-send", json={})
    assert r.status_code == 429 and len(fake.sent) == 5
    info = user_client.get("/api/v1/outreach/drafts").json()
    assert info["sent_today"] == 5 and info["daily_limit"] == 5


def test_there_is_no_bulk_send_endpoint(user_client):
    paths = user_client.get("/openapi.json").json()["paths"]
    assert not any("bulk" in p or "campaign" in p for p in paths)
    assert user_client.post("/api/v1/outreach/draft", json={"recipient": ["a@x.example", "b@x.example"], "recipient_source": "x"}).status_code == 422


def test_sending_to_a_scam_opportunity_needs_explicit_risk_acknowledgement(user_client, world):
    o = setup_job(user_client, SCAM_TEXT)
    fake = world["email_provider"] = FakeEmail()
    d = draft(user_client, o, recipient="hr@scam-corp.example")
    r = user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={})
    assert r.status_code == 409 and "risk" in r.json()["detail"].lower() and fake.sent == []
    assert user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={"acknowledge_risk": True}).json()["status"] == "SENT"


def test_attachments_are_only_sent_once_exported_and_reviewed(user_client, world):
    o = setup_job(user_client)
    fake = world["email_provider"] = FakeEmail()
    r = user_client.post("/api/v1/resumes/generate", json={"opportunity_id": o["id"]}).json()
    d = draft(user_client, o, attachments=[{"type": "resume", "id": r["id"]}])
    assert user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).status_code == 409  # not exported
    user_client.post(f"/api/v1/resumes/{r['id']}/review")
    user_client.post(f"/api/v1/resumes/{r['id']}/export")
    assert user_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={}).json()["status"] == "SENT"
    att = fake.sent[0].attachments
    assert len(att) == 1 and att[0].filename.endswith(".pdf") and att[0].data.startswith(b"%PDF")


# ------------------------------- Gmail OAuth + SMTP -------------------------------
@pytest.fixture()
def google(monkeypatch):
    from app.core import config

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "csecret")
    config.reset_settings_cache()
    yield
    monkeypatch.delenv("GOOGLE_CLIENT_ID")
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET")
    config.reset_settings_cache()


def test_gmail_start_requires_server_setup(user_client):
    r = user_client.get("/api/v1/outreach/google/start")
    assert r.status_code == 409 and "SMTP" in r.json()["detail"]


def test_gmail_oauth_flow_validates_state_uses_pkce_and_stores_encrypted_token(user_client, world, google):
    from urllib.parse import parse_qs, urlparse
    import base64

    url = user_client.get("/api/v1/outreach/google/start").json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["scope"][0].startswith("https://www.googleapis.com/auth/gmail.send") and q["access_type"] == ["offline"]
    assert q["code_challenge_method"] == ["S256"] and q["code_challenge"] and q["state"]
    id_token = "h." + base64.urlsafe_b64encode(json.dumps({"email": "asha@gmail.example"}).encode()).decode().rstrip("=") + ".s"
    seen = {}

    def token(req: httpx.Request):
        seen["form"] = dict(x.split("=", 1) for x in req.content.decode().split("&"))
        return httpx.Response(200, json={"access_token": "at", "refresh_token": "rt-secret-value", "scope": "https://www.googleapis.com/auth/gmail.send openid email", "id_token": id_token})

    world["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(token))
    bad = user_client.get("/api/v1/outreach/google/callback?code=abc&state=forged", follow_redirects=False)
    assert bad.status_code == 303 and "invalid_state" in bad.headers["location"] and not seen
    ok = user_client.get(f"/api/v1/outreach/google/callback?code=abc&state={q['state'][0]}", follow_redirects=False)
    assert ok.status_code == 303 and "gmail=connected" in ok.headers["location"]
    assert seen["form"]["code_verifier"] and seen["form"]["grant_type"] == "authorization_code"
    conns = user_client.get("/api/v1/outreach/connections").json()["connections"]
    assert conns == [{"provider": "gmail", "account": "asha@gmail.example", "status": "connected"}]
    from app.core.database import session_scope
    from app.models import ProviderConnection

    with session_scope() as db:
        row = db.query(ProviderConnection).one()
        assert "rt-secret-value" not in row.encrypted_secret  # encrypted at rest
    replay = user_client.get(f"/api/v1/outreach/google/callback?code=abc&state={q['state'][0]}", follow_redirects=False)
    assert "invalid_state" in replay.headers["location"]  # state is single-use


def test_oauth_state_cannot_be_used_by_another_user(user_client, world, google, second_client):
    from urllib.parse import parse_qs, urlparse

    state = parse_qs(urlparse(user_client.get("/api/v1/outreach/google/start").json()["url"]).query)["state"][0]
    r = second_client.get(f"/api/v1/outreach/google/callback?code=abc&state={state}", follow_redirects=False)
    assert "invalid_state" in r.headers["location"]
    assert second_client.get("/api/v1/outreach/connections").json()["connections"] == []


def test_gmail_provider_sends_through_the_api_and_maps_outcomes():
    from app.providers.email.base import GmailProvider, OutgoingEmail

    def run(status):
        def h(req):
            if "oauth2.googleapis.com" in str(req.url):
                return httpx.Response(200, json={"access_token": "at"})
            assert req.headers["authorization"] == "Bearer at"
            return httpx.Response(status, json={"id": "gm-1"})

        p = GmailProvider(client_id="c", client_secret="s", refresh_token="r", account="me@x.example", client=httpx.AsyncClient(transport=httpx.MockTransport(h)))
        return asyncio.run(p.send(OutgoingEmail(to="a@b.example", subject="s", body="b")))

    assert run(200).status == "SENT" and run(200).message_id == "gm-1"
    assert run(403).status == "FAILED" and run(429).status == "FAILED"
    assert run(503).status == "UNKNOWN"


def test_smtp_connection_is_encrypted_and_send_maps_outcomes(user_client, world):
    import smtplib
    from app.providers.email.base import OutgoingEmail, SmtpProvider

    class Conn:
        def __init__(self, fail=None):
            self.fail, self.sent = fail, []

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, u, p):
            if self.fail == "auth":
                raise smtplib.SMTPAuthenticationError(535, b"bad")

        def send_message(self, m):
            if self.fail == "drop":
                raise smtplib.SMTPServerDisconnected("dropped")
            self.sent.append(m)

    ok = Conn()
    assert asyncio.run(SmtpProvider(host="h", port=587, username="u@x.example", app_password="pw", smtp_factory=lambda h, p: ok).send(OutgoingEmail(to="a@b.example", subject="s", body="b"))).status == "SENT" and ok.sent
    assert asyncio.run(SmtpProvider(host="h", port=587, username="u", app_password="pw", smtp_factory=lambda h, p: Conn("auth")).send(OutgoingEmail(to="a@b.example", subject="s", body="b"))).status == "FAILED"
    assert asyncio.run(SmtpProvider(host="h", port=587, username="u", app_password="pw", smtp_factory=lambda h, p: Conn("drop")).send(OutgoingEmail(to="a@b.example", subject="s", body="b"))).status == "UNKNOWN"
    r = user_client.put("/api/v1/outreach/connections/smtp", json={"host": "smtp.example.com", "port": 587, "username": "u@example.com", "app_password": "pw-12345"})
    assert r.status_code == 200 and "app password" in r.json()["message"].lower()
    assert user_client.get("/api/v1/outreach/connections").json()["connections"][0]["provider"] == "smtp"
    assert user_client.delete("/api/v1/outreach/connections/smtp").status_code == 200
    assert user_client.get("/api/v1/outreach/connections").json()["connections"] == []
