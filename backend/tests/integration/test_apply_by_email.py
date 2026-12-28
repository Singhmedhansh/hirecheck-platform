import json

import httpx
import pytest

from app.core.config import get_settings
from app.services import container
from app.services.outreach.contacts import published_addresses
from tests.helpers import html_page, web
from tests.integration.conftest import put_profile

HTML = html_page("Contact", '<a href="mailto:careers@acme-robotics.example">Careers</a> priya.sharma@acme-robotics.example privacy@acme-robotics.example info@acme-robotics.example hr@other.example')


def add_job(c, **over):
    r = c.post("/api/v1/opportunities/manual", json={"company": "Acme Robotics", "role": "Backend Engineer Intern", "company_domain": "acme-robotics.example", "description": "Requirements: Python and SQL, FastAPI. Interview and coding test.", **over})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture()
def resend(monkeypatch, world):
    """The real Resend provider over a mock transport, allowed for the default test user only."""
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, json={"id": "re_1"})

    s = get_settings()
    monkeypatch.setattr(s, "resend_api_key", "test-key")
    monkeypatch.setattr(s, "resend_from", "AI Compass <apply@hc.example>")
    container.overrides["http_client"] = lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return calls


def allow(monkeypatch, c):
    monkeypatch.setattr(get_settings(), "resend_allowed_users", c.get("/api/v1/auth/me").json()["email"].upper())


def prepare(c, o):
    r = c.post("/api/v1/outreach/applications/prepare", json={"opportunity_id": o["id"]})
    assert r.status_code == 201, r.text
    return r.json()


def test_only_published_role_mailboxes_are_collected():
    assert published_addresses(HTML, "acme-robotics.example") == [("careers@acme-robotics.example", "hiring"), ("info@acme-robotics.example", "general")]


def test_prepare_finds_the_address_and_sends_nothing(user_client, world, resend, monkeypatch):
    allow(monkeypatch, user_client)
    world["fetcher"] = web({"acme-robotics.example/contact": (200, "text/html", HTML)})
    put_profile(user_client)
    p = prepare(user_client, add_job(user_client))
    assert p["draft"]["recipient"] == "careers@acme-robotics.example" and "acme-robotics.example/contact" in p["draft"]["recipient_source"]
    assert "My name is Asha Rao" in p["draft"]["body"] and "Backend Engineer Intern position at Acme Robotics" in p["draft"]["body"]
    assert {"Python", "SQL", "FastAPI"} <= set(p["skills"]) and "resume is attached" in p["draft"]["body"]
    assert p["sender"] == "resend" and resend == []


def test_no_published_address_means_no_recipient(user_client, world):
    put_profile(user_client)
    p = prepare(user_client, add_job(user_client))
    assert p["contacts"] == [] and p["draft"]["recipient"] == "" and p["sender"] is None


def test_send_needs_confirmation_then_goes_once_with_the_resume(user_client, world, resend, monkeypatch):
    allow(monkeypatch, user_client)
    put_profile(user_client)
    p = prepare(user_client, add_job(user_client, recruiter_email="talent@acme-robotics.example"))
    url = f"/api/v1/outreach/drafts/{p['draft']['id']}/send-application"
    assert user_client.post(url, json={"confirmed_accurate": False}).status_code == 422 and resend == []
    r = user_client.post(url, json={"confirmed_accurate": True})
    assert r.status_code == 200 and r.json()["status"] == "SENT", r.text
    sent = json.loads(resend[0].content)
    assert sent["to"] == ["talent@acme-robotics.example"] and sent["reply_to"] == "asha@example.com"
    assert "Asha Rao via HireCheck" in sent["from"] and "apply@hc.example" in sent["from"]
    assert sent["attachments"][0]["filename"] == "Asha-Rao-resume.pdf" and resend[0].headers["idempotency-key"]
    assert user_client.post(url, json={"confirmed_accurate": True}).status_code == 409 and len(resend) == 1
    a = user_client.get("/api/v1/applications").json()["applications"][0]
    assert a["status"] == "EMAILED" and a["submission_mode"] == "email" and a["applied_at"]


def test_platform_sender_is_closed_to_unlisted_accounts_and_capped(user_client, world, resend, monkeypatch):
    put_profile(user_client)
    o = add_job(user_client, recruiter_email="talent@acme-robotics.example")
    p = prepare(user_client, o)
    url = f"/api/v1/outreach/drafts/{p['draft']['id']}/send-application"
    assert p["sender"] is None and user_client.post(url, json={"confirmed_accurate": True}).status_code == 409
    allow(monkeypatch, user_client)
    monkeypatch.setattr(get_settings(), "resend_daily_cap", 0)
    assert user_client.post(url, json={"confirmed_accurate": True}).status_code == 429 and resend == []


def test_another_user_cannot_send_my_application(user_client, second_client, world):
    put_profile(user_client)
    p = prepare(user_client, add_job(user_client))
    assert second_client.post(f"/api/v1/outreach/drafts/{p['draft']['id']}/send-application", json={"confirmed_accurate": True}).status_code == 404


def test_addresses_from_other_sites_are_never_prefilled_and_social_posts_are_ignored(user_client, world):
    from app.providers.search.base import SearchResult, SearchRouter
    from tests.helpers import FakeSearch

    hit = lambda url: SearchResult(title="x", url=url, snippet="write to jobs@acme-robotics.example", provider="fake")  # noqa: E731
    put_profile(user_client)
    world["search"] = SearchRouter({"fake": FakeSearch([hit("https://www.instagram.com/reel/abc")])}, ["fake"])
    assert prepare(user_client, add_job(user_client))["contacts"] == []
    world["search"] = SearchRouter({"fake": FakeSearch([hit("https://blog.example.org/post")])}, ["fake"])
    p = prepare(user_client, add_job(user_client, role="Data Intern"))
    assert [c["kind"] for c in p["contacts"]] == ["unconfirmed"] and p["draft"]["recipient"] == ""
    world["search"] = SearchRouter({"fake": FakeSearch([hit("https://acme-robotics.example/join-us")])}, ["fake"])
    assert prepare(user_client, add_job(user_client, role="Web Intern"))["draft"]["recipient"] == "jobs@acme-robotics.example"


def test_email_reads_as_a_sentence_and_keeps_the_users_skill_order(user_client, world):
    put_profile(user_client)
    p = prepare(user_client, add_job(user_client, role="Office Assistant", description="Greeting visitors and filing papers at reception."))
    assert "In Campus Cab Pool, I built REST APIs" in p["draft"]["body"] and p["skills"][:2] == ["Python", "SQL"]
