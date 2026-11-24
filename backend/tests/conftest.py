from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

# Isolated environment before the app modules read settings.
_TMP = tempfile.mkdtemp(prefix="hirecheck-tests-")
os.environ.update(
    {
        "APP_ENV": "test",
        # Set TEST_DATABASE_URL to run the whole suite against another database (for example Postgres).
        "DATABASE_URL": os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{Path(_TMP, 'test.db').as_posix()}",
        "UPLOAD_DIR": str(Path(_TMP, "uploads")),
        "GENERATED_DIR": str(Path(_TMP, "generated")),
        "TEMP_DIR": str(Path(_TMP, "temp")),
        "APP_ENCRYPTION_KEY": "Xv3cAu2l0aP7oS9Hn1v4Yb8dQe6TgJzKfMwRrUiLcZ0=",
        "APP_SECRET_KEY": "test-secret",
        "FRONTEND_ORIGIN": "http://127.0.0.1:3000",
        "GEMINI_API_KEY": "",
        "GROQ_API_KEY": "",
        "OPENROUTER_API_KEY": "",
        "TAVILY_API_KEY": "",
        "BRAVE_SEARCH_API_KEY": "",
        "OLLAMA_MODEL": "",
        "ALLOW_CLOUD_AI_FOR_PERSONAL_DATA": "false",
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_CLIENT_SECRET": "",
    }
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.api.deps import reset_rate_limits  # noqa: E402
from app.core import config, security  # noqa: E402
from app.core.database import Base, get_engine, init_engine  # noqa: E402
from app.services import container  # noqa: E402

config.reset_settings_cache()
security.reset_fernet()

H = {"X-Requested-With": "hirecheck"}


@pytest.fixture()
def db_engine():
    engine = init_engine(os.environ["DATABASE_URL"])
    import app.models  # noqa: F401

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    reset_rate_limits()
    container.overrides.clear()
    yield engine


@pytest.fixture()
def client(db_engine):
    from app.main import create_app

    app = create_app()
    with TestClient(app, headers=H, base_url="http://127.0.0.1:3000") as c:
        yield c


def register(c: TestClient, email: str = "asha@example.com", name: str = "Asha Rao", password: str = "Sturdy-Pass-123"):
    r = c.post("/api/v1/auth/register", json={"name": name, "email": email, "password": password})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture()
def user_client(client):
    register(client)
    return client


@pytest.fixture()
def second_client(db_engine):
    """A separate browser session for a different user (own cookie jar)."""
    from app.main import create_app

    app = create_app()
    with TestClient(app, headers=H, base_url="http://127.0.0.1:3000") as c:
        register(c, email="ben@example.com", name="Ben Iyer")
        yield c
