"""End-to-end test server. NOT used in normal operation.

Runs the REAL FastAPI app, a REAL SQLite database (fresh, built with Alembic) and a REAL background worker,
but swaps every outbound dependency (websites, job boards, DNS, search, LLM, email) for the fixtures the unit
tests use. That lets Playwright exercise the whole product with no network and no keys. It also exposes
`/__e2e/sent`, which reports how many emails the fake mail provider actually sent.

    python -m tests.e2e_server --port 8100 --frontend-origin http://127.0.0.1:3100
"""
from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--frontend-origin", default="http://127.0.0.1:3100")
    args = ap.parse_args()

    work = Path(tempfile.mkdtemp(prefix="hirecheck-e2e-"))
    db = work / "e2e.db"
    os.environ.update(
        {
            "APP_ENV": "test",
            "DATABASE_URL": f"sqlite:///{db.as_posix()}",
            "UPLOAD_DIR": str(work / "uploads"),
            "GENERATED_DIR": str(work / "generated"),
            "TEMP_DIR": str(work / "temp"),
            "APP_ENCRYPTION_KEY": "Xv3cAu2l0aP7oS9Hn1v4Yb8dQe6TgJzKfMwRrUiLcZ0=",
            "FRONTEND_ORIGIN": args.frontend_origin,
            "GEMINI_API_KEY": "", "GROQ_API_KEY": "", "OPENROUTER_API_KEY": "", "TAVILY_API_KEY": "", "BRAVE_SEARCH_API_KEY": "", "OLLAMA_MODEL": "",
            "ALEMBIC_DATABASE_URL": f"sqlite:///{db.as_posix()}",
        }
    )
    # Build the schema with the real migration, so E2E also proves the migration works.
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)

    from app.core import config

    config.reset_settings_cache()
    from app.core.database import init_engine
    from app.providers.llm.router import LLMRouter
    from app.services import container
    from tests.helpers import FakeDns, FakeEmail, ats_client, html_page, no_search, web

    init_engine(os.environ["DATABASE_URL"])
    fake_mail = FakeEmail()
    container.overrides.update(
        {
            "fetcher": web(
                {
                    "acme-robotics.example/": (200, "text/html", html_page("Acme Robotics", "Acme Robotics builds warehouse robots.")),
                    "acme-robotics.example/careers": (200, "text/html", html_page("Careers at Acme Robotics", "<ul><li>Backend Engineer Intern - Bengaluru</li></ul>")),
                }
            ),
            "dns": FakeDns(),
            "ats_client": ats_client(),
            "search": no_search(),
            "router": LLMRouter({}, []),
            "email_provider": fake_mail,
        }
    )

    from fastapi import APIRouter

    from app.main import create_app
    from app.worker import process_one

    app = create_app()
    extra = APIRouter()

    @extra.get("/__e2e/sent")
    def sent():
        return {"count": len(fake_mail.sent), "recipients": [m.to for m in fake_mail.sent]}

    app.include_router(extra)

    # FastAPI ignores on_event handlers when the app defines a lifespan, so wrap the lifespan itself.
    from contextlib import asynccontextmanager

    original = app.router.lifespan_context

    @asynccontextmanager
    async def with_worker(a):
        async with original(a):
            async def loop():  # the same loop app.worker runs, hosted in-process so it shares the fixtures
                while True:
                    if not await process_one():
                        await asyncio.sleep(0.5)

            task = asyncio.get_running_loop().create_task(loop())
            try:
                yield
            finally:
                task.cancel()

    app.router.lifespan_context = with_worker

    import uvicorn

    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
