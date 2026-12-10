# System architecture
- **Frontend**: Next.js 16 on Vercel (`frontend/`). Calls `/api/v1/*`, rewritten to the backend via `API_URL`. No provider keys ever reach the browser.
- **Backend**: FastAPI + SQLAlchemy + Alembic (`backend/`), on Render (free web service). SQLite locally; Postgres supported through `DATABASE_URL`. Do not rely on SQLite on serverless. Migrations 0001 to 0003.
- **Worker**: an in-process task loop (`RUN_WORKER_IN_PROCESS=true`) drains a persisted task queue for agent runs.
- **Secrets**: Fernet-encrypted at rest, server-side only. User tokens (Gmail OAuth) are stored encrypted.
- **Safety layers**: CSRF header on mutations, SSRF-safe fetcher (public IPs only, redirect re-validation, size/time limits, IDNA hosts), per-user row isolation, approval gates before any outward action.
- **Data**: users, profile, opportunities, verification_runs (score, risk_score, coverage_pct, availability, explanation, checks, ai_review), evidence_items, risk_flags, match_runs, resumes, outreach, agent runs/steps, applications.
