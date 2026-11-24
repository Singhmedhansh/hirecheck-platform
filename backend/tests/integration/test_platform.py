"""Migrations, task queue, onboarding, settings, security primitives and app start with no keys."""
import asyncio
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from tests.integration.conftest import put_profile, world  # noqa: F401

BACKEND = Path(__file__).resolve().parents[2]


def test_alembic_builds_a_fresh_database_from_zero(tmp_path):
    db = tmp_path / "fresh.db"
    env = {**os.environ, "ALEMBIC_DATABASE_URL": f"sqlite:///{db.as_posix()}"}
    up = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert up.returncode == 0, up.stderr
    insp = inspect(create_engine(f"sqlite:///{db.as_posix()}"))
    tables = set(insp.get_table_names())
    required = {"users", "user_sessions", "candidate_profiles", "educations", "experiences", "skills", "projects", "opportunities", "verification_runs", "evidence_items", "risk_flags",
                "match_runs", "resume_versions", "cover_letters", "email_drafts", "applications", "agent_runs", "background_tasks", "provider_connections", "consent_records", "audit_events"}
    assert required <= tables
    # every user-owned table carries a user_id for tenant isolation
    for t in ("opportunities", "resume_versions", "email_drafts", "applications", "agent_runs", "match_runs", "approval_items", "uploaded_files", "provider_connections"):
        assert "user_id" in {c["name"] for c in insp.get_columns(t)}, t
    down = subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert down.returncode == 0, down.stderr


def test_models_and_migration_agree(tmp_path):
    """A new migration is needed whenever a model changes: `alembic check` must find no drift."""
    db = tmp_path / "drift.db"
    env = {**os.environ, "ALEMBIC_DATABASE_URL": f"sqlite:///{db.as_posix()}"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True, capture_output=True)
    chk = subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert chk.returncode == 0, chk.stdout + chk.stderr


def test_sqlite_uses_wal_and_foreign_keys(db_engine):
    if db_engine.dialect.name != "sqlite":
        import pytest

        pytest.skip("SQLite-specific settings; Postgres enforces foreign keys natively")
    with db_engine.connect() as c:
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert c.exec_driver_sql("PRAGMA journal_mode").scalar().lower() == "wal"


def test_app_starts_with_every_optional_key_blank(client):
    from app.core.config import get_settings

    s = get_settings()
    assert not any([s.gemini_api_key, s.groq_api_key, s.openrouter_api_key, s.tavily_api_key, s.brave_search_api_key, s.google_client_id])
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_data_persists_across_a_restart(user_client, world):
    from app.core.database import init_engine
    from tests.conftest import H
    from fastapi.testclient import TestClient
    from app.main import create_app

    put_profile(user_client)
    user_client.post("/api/v1/opportunities", json={"text": "Acme Robotics is hiring a Backend Engineer Intern\nLocation: Bengaluru\nRequirements: Python"})
    cookies = dict(user_client.cookies)
    init_engine(os.environ["DATABASE_URL"])  # simulate a process restart: new engine, same file
    c2 = TestClient(create_app(), headers=H, base_url="http://127.0.0.1:3000", cookies=cookies)
    assert c2.get("/api/v1/profile").json()["full_name"] == "Asha Rao"
    assert len(c2.get("/api/v1/opportunities").json()) == 1


# ------------------------------- task queue -------------------------------
def test_queue_claim_is_atomic_and_single_winner(db_engine):
    from app.core.database import session_scope
    from app.tasks import queue

    with session_scope() as db:
        queue.enqueue(db, "agent_run", {"run_id": "x"})
    a, b = queue.claim_next("w1"), queue.claim_next("w2")
    assert a is not None and b is None and a["task_type"] == "agent_run"


def test_stale_running_tasks_are_recovered_or_flagged_not_silently_repeated(db_engine):
    from app.core.database import session_scope
    from app.models import BackgroundTask
    from app.models.base import utcnow
    from app.tasks import queue

    with session_scope() as db:
        safe = queue.enqueue(db, "agent_run", {"run_id": "r"})
        unsafe = queue.enqueue(db, "send_email", {"draft": "d"})
        for t in (safe, unsafe):
            t.status, t.heartbeat_at, t.attempts = "running", utcnow() - timedelta(minutes=30), 1
        ids = (safe.id, unsafe.id)
    assert queue.recover_interrupted() == 2
    with session_scope() as db:
        assert db.get(BackgroundTask, ids[0]).status == "queued"  # idempotent task: safe to re-run
        t = db.get(BackgroundTask, ids[1])
        assert t.status == "interrupted" and "stopped" in t.error  # non-idempotent: flagged, never auto-repeated


def test_failed_task_is_recorded_with_its_error(db_engine):
    from app.core.database import session_scope
    from app.models import BackgroundTask
    from app.tasks import queue
    from app.worker import process_one

    with session_scope() as db:
        t = queue.enqueue(db, "does_not_exist", {})
        tid = t.id
    assert asyncio.run(process_one()) is True
    with session_scope() as db:
        row = db.get(BackgroundTask, tid)
        assert row.status == "failed" and "Unknown task type" in row.error


def test_orphaned_running_agent_run_is_failed_honestly(user_client, world):
    from app.core.database import session_scope
    from app.models import AgentRun, BackgroundTask
    from app.worker import _fail_orphaned_runs

    put_profile(user_client)
    r = user_client.post("/api/v1/agent/runs", json={}).json()
    with session_scope() as db:
        db.get(AgentRun, r["id"]).status = "RUNNING"
        for t in db.query(BackgroundTask).all():
            t.status = "interrupted"
    _fail_orphaned_runs()
    got = user_client.get(f"/api/v1/agent/runs/{r['id']}").json()
    assert got["status"] == "FAILED" and "Nothing was sent" in got["error"]


# ------------------------------- onboarding / settings -------------------------------
def test_onboarding_wizard_state_and_completion(client):
    from tests.conftest import register

    register(client, "new@example.com", "New User")
    s = client.get("/api/v1/onboarding").json()
    assert s["completed"] is False and s["step"] == 0
    client.patch("/api/v1/onboarding", json={"step": 3})
    assert client.get("/api/v1/onboarding").json()["step"] == 3
    client.put("/api/v1/profile", json={"full_name": ""})
    assert client.post("/api/v1/onboarding/complete").status_code == 422  # needs a name
    client.put("/api/v1/profile", json={"full_name": "New User", "target_roles": ["Analyst"]})
    assert client.post("/api/v1/onboarding/complete").status_code == 200
    assert client.get("/api/v1/auth/me").json()["onboarding_completed_at"]


def test_every_new_user_gets_their_own_empty_profile_not_a_shared_default(client, second_client):
    from tests.conftest import register

    register(client, "one@example.com", "One Person")
    a, b = client.get("/api/v1/profile").json(), second_client.get("/api/v1/profile").json()
    assert a["id"] != b["id"] and a["full_name"] == "One Person" and b["full_name"] == "Ben Iyer"
    assert a["skills"] == [] and a["email"] == "one@example.com"


def test_approval_gates_cannot_be_switched_off_via_settings(user_client):
    s = user_client.get("/api/v1/settings").json()
    assert s["locked"] == {"require_approval_to_send": True, "require_approval_to_submit": True}
    r = user_client.put("/api/v1/settings", json={"agent": {"require_approval": False}, "require_approval_to_send": False})
    assert user_client.get("/api/v1/settings").json()["locked"]["require_approval_to_send"] is True
    assert user_client.put("/api/v1/settings", json={"agent": {"max_opportunities": 500}}).status_code == 422
    assert user_client.put("/api/v1/settings", json={"daily_email_limit": 500}).status_code == 422


def test_consent_is_explicit_per_category_and_revocable(user_client):
    c = user_client.get("/api/v1/consents").json()
    assert c["platform_allows_cloud_ai"] is False and c["categories"] == {"profile": False, "resume": False, "job_text": False}
    user_client.put("/api/v1/consents", json={"category": "resume", "granted": True})
    assert user_client.get("/api/v1/consents").json()["categories"]["resume"] is True
    user_client.put("/api/v1/consents", json={"category": "resume", "granted": False})
    assert user_client.get("/api/v1/consents").json()["categories"]["resume"] is False
    assert user_client.put("/api/v1/consents", json={"category": "everything", "granted": True}).status_code == 422


def test_provider_status_reports_honestly_with_nothing_configured(user_client):
    s = user_client.get("/api/v1/providers/status").json()
    assert all(p["configured"] is False for p in s["llm"]["providers"])
    assert s["search"]["configured"] == {"tavily": False, "brave": False, "gemini": False} and s["email"]["gmail_oauth_configured"] is False
    assert "never need your own" in s["llm"]["note"]


# ------------------------------- security primitives -------------------------------
def test_encryption_roundtrip_and_tamper_detection():
    from app.core.security import decrypt_secret, encrypt_secret

    tok = encrypt_secret("refresh-token-abc")
    assert tok != "refresh-token-abc" and decrypt_secret(tok) == "refresh-token-abc"
    assert decrypt_secret(tok[:-4] + "AAAA") is None


def test_password_hashing_is_salted_and_verifies():
    from app.core.security import hash_password, verify_password

    a, b = hash_password("Sturdy-Pass-123"), hash_password("Sturdy-Pass-123")
    assert a != b and verify_password("Sturdy-Pass-123", a) and not verify_password("sturdy-pass-123", a) and not verify_password("x", "garbage")


def test_storage_paths_cannot_escape_the_root(tmp_path):
    from app.core.security import safe_filename, storage_path

    assert storage_path(str(tmp_path), "u1/file.pdf").parent.name == "u1"
    for bad in ("../outside.txt", "..\\outside.txt", "/etc/passwd", "u1/../../x"):
        with pytest.raises(ValueError):
            storage_path(str(tmp_path), bad)
    assert safe_filename("../../evil name.pdf") == "evil name.pdf" and safe_filename("") == "file"


def test_logs_redact_secrets():
    import logging
    from app.core.logging import RedactFilter

    rec = logging.LogRecord("x", logging.INFO, "f", 1, "calling with api_key=AIzaSyA1234567890abcdefghijk and Bearer abcdef1234567890ZZ", (), None)
    RedactFilter().filter(rec)
    assert "AIzaSy" not in rec.getMessage() and "abcdef1234567890ZZ" not in rec.getMessage()


def test_unhandled_errors_do_not_leak_stack_traces(user_client, world, monkeypatch):
    from app.api.v1 import opportunities

    async def boom(*a, **k):
        raise RuntimeError("secret internal detail /home/x/.env")

    monkeypatch.setattr(opportunities, "extract_opportunity", boom)
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.conftest import H

    c = TestClient(create_app(), headers=H, base_url="http://127.0.0.1:3000", raise_server_exceptions=False, cookies=dict(user_client.cookies))
    r = c.post("/api/v1/opportunities", json={"text": "x" * 40})
    assert r.status_code == 500 and "secret internal detail" not in r.text and "Traceback" not in r.text


def test_verify_endpoint_is_rate_limited(user_client, world):
    o = user_client.post("/api/v1/opportunities/manual", json={"company": "Acme", "role": "Intern"}).json()
    codes = [user_client.post(f"/api/v1/opportunities/{o['id']}/verify").status_code for _ in range(23)]
    assert 429 in codes and codes[0] == 200


def test_no_secret_values_are_in_the_example_env():
    text = (BACKEND.parent / ".env.example").read_text() if (BACKEND.parent / ".env.example").exists() else ""
    for line in text.splitlines():
        if line.startswith(("GEMINI_API_KEY=", "GROQ_API_KEY=", "OPENROUTER_API_KEY=", "TAVILY_API_KEY=", "BRAVE_SEARCH_API_KEY=", "GOOGLE_CLIENT_SECRET=")):
            assert line.split("=", 1)[1].strip() == "", line
