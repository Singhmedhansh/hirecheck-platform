"""Authentication, CSRF protection and strict cross-user data isolation."""
import pytest

from tests.conftest import H, register
from tests.integration.conftest import GOOD_TEXT, SCAM_TEXT, put_profile, world  # noqa: F401


# ------------------------------- auth -------------------------------
def test_unauthenticated_requests_are_rejected(client):
    for path in ("/api/v1/profile", "/api/v1/opportunities", "/api/v1/applications", "/api/v1/approvals", "/api/v1/resumes", "/api/v1/agent/runs", "/api/v1/outreach/drafts", "/api/v1/settings"):
        assert client.get(path).status_code == 401, path


def test_register_sets_httponly_samesite_cookie_and_hides_hash(client):
    r = client.post("/api/v1/auth/register", json={"name": "A", "email": "a@example.com", "password": "Sturdy-Pass-123"})
    assert r.status_code == 201
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "hc_session" in cookie
    assert "password" not in r.text.lower()


@pytest.mark.parametrize("pw", ["short1A", "alllowercase123", "NoDigitsHereAtAll"])
def test_weak_passwords_rejected(client, pw):
    r = client.post("/api/v1/auth/register", json={"name": "A", "email": "w@example.com", "password": pw})
    assert r.status_code == 422


def test_duplicate_email_rejected_case_insensitively(client):
    register(client, "dup@example.com")
    r = client.post("/api/v1/auth/register", json={"name": "B", "email": "DUP@Example.com", "password": "Sturdy-Pass-123"})
    assert r.status_code == 409


def test_login_logout_and_session_invalidated(client):
    register(client, "l@example.com")
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "l@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "L@example.com", "password": "Sturdy-Pass-123"}).status_code == 200
    assert client.get("/api/v1/auth/me").json()["email"] == "l@example.com"


def test_login_error_does_not_reveal_whether_email_exists(client):
    register(client, "known@example.com")
    a = client.post("/api/v1/auth/login", json={"email": "known@example.com", "password": "nope"})
    b = client.post("/api/v1/auth/login", json={"email": "unknown@example.com", "password": "nope"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_account_locks_after_repeated_failures(client):
    register(client, "lock@example.com")
    client.post("/api/v1/auth/logout")
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": "lock@example.com", "password": "bad"})
    r = client.post("/api/v1/auth/login", json={"email": "lock@example.com", "password": "Sturdy-Pass-123"})
    assert r.status_code == 429


def test_change_password_signs_out_other_sessions(client, db_engine):
    from fastapi.testclient import TestClient
    from app.main import create_app

    register(client, "pw@example.com")
    other = TestClient(create_app(), headers=H, base_url="http://127.0.0.1:3000")
    other.post("/api/v1/auth/login", json={"email": "pw@example.com", "password": "Sturdy-Pass-123"})
    assert other.get("/api/v1/auth/me").status_code == 200
    r = client.post("/api/v1/auth/change-password", json={"current_password": "Sturdy-Pass-123", "new_password": "Another-Pass-456"})
    assert r.status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 200


# ------------------------------- CSRF / origin -------------------------------
def test_mutating_request_without_custom_header_is_rejected(client):
    register(client, "csrf@example.com")
    r = client.post("/api/v1/opportunities/manual", json={"company": "X"}, headers={"X-Requested-With": ""})
    assert r.status_code == 403


def test_cross_origin_post_is_rejected(client):
    register(client, "origin@example.com")
    r = client.put("/api/v1/profile", json={"full_name": "Evil"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_security_headers_present(client):
    r = client.get("/api/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"


# ------------------------------- isolation -------------------------------
def _seed(c):
    """Give a user one of every kind of private record and return their ids."""
    put_profile(c)
    ids = {}
    ids["opp"] = c.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()["id"]
    c.post(f"/api/v1/opportunities/{ids['opp']}/verify")
    ids["match"] = c.post(f"/api/v1/opportunities/{ids['opp']}/match").json()["id"]
    r = c.post("/api/v1/resumes/generate", json={"opportunity_id": ids["opp"]}).json()
    ids["resume"] = r["id"]
    c.post(f"/api/v1/resumes/{r['id']}/review")
    c.post(f"/api/v1/resumes/{r['id']}/export")
    ids["letter"] = c.post("/api/v1/cover-letters/generate", json={"opportunity_id": ids["opp"]}).json()["id"]
    c.post(f"/api/v1/cover-letters/{ids['letter']}/approve")
    ids["draft"] = c.post("/api/v1/outreach/draft", json={"opportunity_id": ids["opp"], "recipient": "talent@acme-robotics.example", "recipient_source": "Job listing"}).json()["id"]
    ids["app"] = c.post("/api/v1/applications", json={"opportunity_id": ids["opp"]}).json()["id"]
    c.post(f"/api/v1/applications/{ids['app']}/prepare")
    c.post(f"/api/v1/applications/{ids['app']}/submit", json={"acknowledge_risk": True})
    ids["approval"] = c.get("/api/v1/approvals").json()[0]["id"]
    ids["run"] = c.post("/api/v1/agent/runs", json={}).json()["id"]
    ids["source"] = c.post("/api/v1/discovery/sources", json={"kind": "greenhouse", "token": "acme", "label": "Acme Robotics"}).json()["id"]
    return ids


def test_one_user_cannot_read_or_change_anothers_records(user_client, world, second_client):
    from fastapi.testclient import TestClient
    from app.main import create_app

    ids = _seed(user_client)
    intruder = second_client
    probes = [
        ("get", f"/api/v1/opportunities/{ids['opp']}"), ("patch", f"/api/v1/opportunities/{ids['opp']}", {"company": "Hacked"}), ("delete", f"/api/v1/opportunities/{ids['opp']}"),
        ("post", f"/api/v1/opportunities/{ids['opp']}/verify"), ("get", f"/api/v1/opportunities/{ids['opp']}/verification"), ("get", f"/api/v1/opportunities/{ids['opp']}/evidence"),
        ("post", f"/api/v1/opportunities/{ids['opp']}/match"), ("get", f"/api/v1/opportunities/{ids['opp']}/match"), ("post", f"/api/v1/opportunities/{ids['opp']}/skill-gap"),
        ("get", f"/api/v1/resumes/{ids['resume']}"), ("put", f"/api/v1/resumes/{ids['resume']}", {"content": {}}), ("post", f"/api/v1/resumes/{ids['resume']}/review"),
        ("post", f"/api/v1/resumes/{ids['resume']}/export"), ("get", f"/api/v1/resumes/{ids['resume']}/download?format=pdf"), ("get", f"/api/v1/resumes/{ids['resume']}/download?format=docx"),
        ("delete", f"/api/v1/resumes/{ids['resume']}"),
        ("put", f"/api/v1/cover-letters/{ids['letter']}", {"content": "x" * 30}), ("post", f"/api/v1/cover-letters/{ids['letter']}/approve"), ("get", f"/api/v1/cover-letters/{ids['letter']}/download?format=pdf"),
        ("get", f"/api/v1/outreach/drafts/{ids['draft']}"), ("put", f"/api/v1/outreach/drafts/{ids['draft']}", {"subject": "x"}), ("delete", f"/api/v1/outreach/drafts/{ids['draft']}"),
        ("post", f"/api/v1/outreach/drafts/{ids['draft']}/approve-and-send", {}), ("post", f"/api/v1/outreach/drafts/{ids['draft']}/mailto"), ("post", f"/api/v1/outreach/drafts/{ids['draft']}/reconcile", {"outcome": "sent"}),
        ("get", f"/api/v1/applications/{ids['app']}"), ("patch", f"/api/v1/applications/{ids['app']}", {"notes": "x"}), ("post", f"/api/v1/applications/{ids['app']}/prepare"),
        ("post", f"/api/v1/applications/{ids['app']}/submit", {}), ("post", f"/api/v1/applications/{ids['app']}/confirm-submitted"), ("delete", f"/api/v1/applications/{ids['app']}"),
        ("post", f"/api/v1/approvals/{ids['approval']}/approve", {}), ("post", f"/api/v1/approvals/{ids['approval']}/reject"),
        ("get", f"/api/v1/agent/runs/{ids['run']}"), ("post", f"/api/v1/agent/runs/{ids['run']}/cancel"),
        ("delete", f"/api/v1/discovery/sources/{ids['source']}"),
    ]
    for method, url, *body in probes:
        r = getattr(intruder, method)(url, **({"json": body[0]} if body else {}))
        assert r.status_code == 404, f"{method.upper()} {url} -> {r.status_code}: {r.text[:120]}"
    # the intruder's own lists are empty and the owner's data is untouched
    for path in ("/api/v1/opportunities", "/api/v1/resumes", "/api/v1/cover-letters", "/api/v1/applications", "/api/v1/approvals", "/api/v1/agent/runs", "/api/v1/discovery/sources"):
        body = intruder.get(path).json()
        assert (body["applications"] if isinstance(body, dict) and "applications" in body else body) == [], path
    assert intruder.get("/api/v1/outreach/drafts").json()["drafts"] == []
    assert intruder.get("/api/v1/profile").json()["full_name"] == "Ben Iyer"
    owner = user_client.get(f"/api/v1/opportunities/{ids['opp']}").json()
    assert owner["company"] == "Acme Robotics" and user_client.get("/api/v1/profile").json()["full_name"] == "Asha Rao"
    assert user_client.get(f"/api/v1/approvals").json()[0]["status"] == "PENDING"


def test_cannot_attach_another_users_documents_or_link_foreign_opportunity(user_client, world, second_client):
    ids = _seed(user_client)
    put_profile(second_client, full_name="Ben Iyer", email="ben@example.com")
    mine = second_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT}).json()["id"]
    # foreign opportunity id in generate / draft / application
    assert second_client.post("/api/v1/resumes/generate", json={"opportunity_id": ids["opp"]}).status_code == 404
    assert second_client.post("/api/v1/outreach/draft", json={"opportunity_id": ids["opp"]}).status_code == 404
    assert second_client.post("/api/v1/applications", json={"opportunity_id": ids["opp"]}).status_code == 404
    # attaching a foreign resume to my own draft is refused at send time
    d = second_client.post("/api/v1/outreach/draft", json={"opportunity_id": mine, "recipient": "talent@acme-robotics.example", "recipient_source": "Listing", "attachments": [{"type": "resume", "id": ids["resume"]}]}).json()
    container_override = world
    from tests.helpers import FakeEmail

    container_override["email_provider"] = FakeEmail()
    r = second_client.post(f"/api/v1/outreach/drafts/{d['id']}/approve-and-send", json={"acknowledge_risk": True})
    assert r.status_code == 404 and container_override["email_provider"].sent == []


def test_export_contains_only_own_data_and_no_secrets(user_client, world, second_client):
    _seed(user_client)
    user_client.put("/api/v1/outreach/connections/smtp", json={"host": "smtp.example.com", "port": 587, "username": "asha@example.com", "app_password": "app-pass-1234"})
    data = user_client.get("/api/v1/data/export").text
    assert "app-pass-1234" not in data and "encrypted_secret" not in data and "password_hash" not in data
    assert "Asha Rao" in data and "Ben Iyer" not in data
    other = second_client.get("/api/v1/data/export").text
    assert "Asha Rao" not in other and "Acme Robotics" not in other


def test_delete_all_data_and_account_remove_everything_including_files(user_client, world, second_client):
    import os
    from app.core.config import get_settings

    ids = _seed(user_client)
    uid = user_client.get("/api/v1/auth/me").json()["id"]
    udir = os.path.join(get_settings().generated_dir, uid)
    assert os.path.isdir(udir) and os.listdir(udir)
    r = user_client.request("DELETE", "/api/v1/data", json={"confirm": "nope"})
    assert r.status_code == 400
    assert user_client.request("DELETE", "/api/v1/data", json={"confirm": "DELETE"}).status_code == 200
    assert user_client.get("/api/v1/opportunities").json() == [] and user_client.get("/api/v1/resumes").json() == []
    assert user_client.get("/api/v1/auth/me").status_code == 200  # account remains
    assert not os.path.isdir(udir) or os.listdir(udir) == []  # generated files were removed from disk
    # full account deletion
    user_client.post("/api/v1/opportunities", json={"text": GOOD_TEXT})
    bad = user_client.request("DELETE", "/api/v1/auth/account", json={"password": "wrong", "confirm": "DELETE"})
    assert bad.status_code == 400
    ok = user_client.request("DELETE", "/api/v1/auth/account", json={"password": "Sturdy-Pass-123", "confirm": "DELETE"})
    assert ok.status_code == 200 and user_client.get("/api/v1/auth/me").status_code == 401
    assert user_client.post("/api/v1/auth/login", json={"email": "asha@example.com", "password": "Sturdy-Pass-123"}).status_code == 401
    assert second_client.get("/api/v1/profile").json()["full_name"] == "Ben Iyer"  # other users unaffected


def test_provider_status_never_leaks_credentials(user_client, world):
    user_client.put("/api/v1/outreach/connections/smtp", json={"host": "smtp.example.com", "port": 587, "username": "u@example.com", "app_password": "super-secret-app-pw"})
    user_client.put("/api/v1/ats/connections/greenhouse", json={"api_key": "gh-employer-key-123456"})
    for path in ("/api/v1/providers/status", "/api/v1/outreach/connections", "/api/v1/ats/connections", "/api/v1/settings"):
        body = user_client.get(path).text
        assert "super-secret-app-pw" not in body and "gh-employer-key-123456" not in body and "encrypted" not in body.lower(), path


def test_login_finds_the_account_however_the_email_was_typed(client):
    r = client.post("/api/v1/auth/register", json={"name": "Asha", "email": " Asha.Rao@Example.COM ", "password": "Sturdy-Pass-123"})
    assert r.status_code == 201 and r.json()["email"] == "asha.rao@example.com"
    client.post("/api/v1/auth/logout")
    for typed in ("asha.rao@example.com", "ASHA.RAO@EXAMPLE.COM", "  Asha.Rao@example.com "):
        ok = client.post("/api/v1/auth/login", json={"email": typed, "password": "Sturdy-Pass-123"})
        assert ok.status_code == 200, typed
        client.post("/api/v1/auth/logout")
    assert client.post("/api/v1/auth/login", json={"email": "asha.rao@example.com", "password": "wrong-Pass-123"}).status_code == 401
