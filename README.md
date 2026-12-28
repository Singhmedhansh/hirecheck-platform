# HireCheck

**Verify before you trust. Prepare before you apply. Keep every application organised.**

HireCheck is an evidence-first career workspace for students and early-career job seekers. Each person has their own account and profile. They can:

1. **Verify an opportunity** (pasted message, link, PDF/DOCX or screenshot) against official sources, with a score that always shows its **evidence coverage**, every risk signal quoted from the text, and an evidence ledger of sources.
2. **Discover and match jobs** from employer job boards (Greenhouse, Lever) and, if configured, web search, ranked against their *confirmed* profile, with a skill-gap report.
3. **Prepare** a truthful resume and cover letter (only facts they confirmed), and a recruiter email draft.
4. **Apply with control**: an agent prepares packs and *proposes* actions; nothing is sent or submitted until the person approves that exact action. Applications are tracked, and a hand-off to an employer's site is never shown as "submitted".

It runs locally with **no Supabase, Firebase or hosted database**: FastAPI + SQLite + Next.js. **Every API key is optional**; with all of them blank, verification rules, profiles, matching, resume/cover-letter templates, the tracker, the approval queue and the agent (over employer boards) all work.

> **Scope note.** The credibility score is an *evidence-support heuristic*, not a probability that a job is genuine or fake. HireCheck never claims "100% genuine", never treats *unknown* as *fail*, and never auto-submits applications to third-party portals. See [docs/IMPLEMENTATION_NOTES.md](docs/IMPLEMENTATION_NOTES.md) for exactly how it works.

## Quick start

Requirements: **Python 3.12+** and **Node.js 20.9+** (no Docker, no database server).

**Windows (PowerShell)**
```powershell
.\scripts\setup.ps1        # venv, packages, .env (with a generated encryption key), database, web app
.\scripts\start-dev.ps1    # API + background worker + web app, each in its own window
```

**macOS / Linux**
```bash
./scripts/setup.sh
./scripts/start-dev.sh     # Ctrl+C stops everything
```

| | URL |
|---|---|
| Web app | http://127.0.0.1:3000 |
| API docs (Swagger) | http://127.0.0.1:8000/docs |
| Logs | `logs/` |

Create an account, complete the short setup wizard, and you are in. On *Verify opportunity* there are two demos you can load: a real, currently open job at Stripe (as a link) and a clearly labelled **DEMO DATA** scam-style message.

<details><summary>Manual commands, if the scripts do not work</summary>

```bash
# backend
cd backend
python -m venv .venv                      # Windows: py -3.12 -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # macOS/Linux: .venv/bin/pip
cp ../.env.example ../.env                # then set APP_ENCRYPTION_KEY (see the comment inside)
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
.venv/Scripts/python -m app.worker        # second terminal: background worker for agent runs

# web app (third terminal)
cd frontend && npm install && npm run dev -- --hostname 127.0.0.1 --port 3000
```
</details>

## Configuration (all optional)

Copy `.env.example` to `.env`. **AI and search keys are platform keys set once by whoever runs the install; end users never enter them.**

| To enable | Set in `.env` | Notes |
|---|---|---|
| **Groq** (primary AI) | `GROQ_API_KEY`, `GROQ_MODEL` | Reads each job ad as a second opinion. Several keys may be listed, comma-separated. Recommended: `qwen/qwen3.8-27b`. |
| **Gemini** (fallback AI + search) | `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_SEARCH_MODEL` | Fallback AI (`gemini-3.5-flash-lite`) and web search via Google Search grounding (`gemini-2.5-flash`). |
| OpenRouter / local Ollama | `OPENROUTER_*`, `OLLAMA_MODEL` | Optional extra fallbacks. |
| Web search | `TAVILY_API_KEY` and/or `BRAVE_SEARCH_API_KEY` | Better than the Gemini fallback, which is limited to ~20 searches a day on a free key. Without any, those checks show *Unknown*. |
| Gmail sending | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Each user then connects *their own* Gmail with OAuth. HireCheck never sees a password. |

How the AI is used (and why it cannot change the score), why these models were chosen, provider order, retry/fallback behaviour and what to smoke-test first are in [docs/API_INTEGRATIONS.md](docs/API_INTEGRATIONS.md). Personal data (resume/profile) is **never** sent to a cloud AI unless the operator enables it **and** the user opts in per category.

## What works with no keys

Account and onboarding · resume import (PDF/DOCX, rule-based parsing into a *review draft*) · opportunity intake (text, link, PDF, DOCX, manual; screenshot needs local Tesseract) · the full verification rule engine with evidence ledger · employer-board discovery (Greenhouse/Lever public APIs) · candidate matching and skill gap · resume/cover-letter/email templates and DOCX/PDF export · `mailto:` drafts (always labelled *not sent*) · the application agent, approval queue and tracker.

## What needs credentials or permissions

| Capability | Needs | Without it |
|---|---|---|
| AI extraction/wording | a platform AI key (+ user consent for personal data) | built-in rules and templates |
| Web search / reputation check | Tavily or Brave key | those checks show **Unknown** (never "fail") |
| Sending email | user connects Gmail OAuth or SMTP app password | draft + `mailto:` (not sent) |
| **API submission** to Greenhouse/Lever | an **employer-side** API key an ordinary candidate does not have | **official-site hand-off** with a ready pack |

## Tests

```bash
cd backend  && .venv/Scripts/python -m pytest -q      # unit + integration (mocked HTTP, no keys)
cd frontend && npm test                               # component/page tests
cd frontend && npm run e2e                            # Playwright against HireCheck itself (fixture backend)
```

Current results and known gaps are in [BUILD_STATUS.md](BUILD_STATUS.md).

## Documentation

- [docs/USER_GUIDE.md](docs/USER_GUIDE.md): using HireCheck
- [docs/IMPLEMENTATION_NOTES.md](docs/IMPLEMENTATION_NOTES.md): architecture decisions, scoring definition, deviations
- [docs/SECURITY_AND_PRIVACY.md](docs/SECURITY_AND_PRIVACY.md): threat model, controls, deployment checklist
- [docs/API_INTEGRATIONS.md](docs/API_INTEGRATIONS.md): providers, fallback, setup

## Layout

```
backend/   FastAPI, SQLAlchemy 2, Alembic, SQLite; app/{api,core,models,providers,rules,services,tasks}; worker.py
frontend/  Next.js App Router, Tailwind, TanStack Query, React Hook Form + Zod, Recharts
scripts/   setup / start for PowerShell and bash
docs/      guides and notes
```

---

## Handoff

Everything a new maintainer needs to pick this up. Verified status and known gaps live in [BUILD_STATUS.md](BUILD_STATUS.md).

### Status

| Area | State |
|---|---|
| Backend tests | 248 passing (`pytest`) |
| Frontend tests | 44 passing (Vitest) |
| End-to-end | 8 passing (Playwright: signup, onboarding, verify, resume, email approval, agent, hand-off, tracker, cross-account isolation) |
| Typecheck / lint / build | clean / clean / 15 routes |
| Live external providers | **not yet exercised**: Gemini, Groq, OpenRouter, Ollama, Tavily, Brave, Greenhouse/Lever, Gmail, SMTP are tested against mocks only |

### How the system fits together

```
Browser ──> Next.js (port 3000) ──/api/v1/* rewrite──> FastAPI (port 8000) ──> SQLite (backend/data/hirecheck.db)
                                                              ^
                                       Worker (python -m app.worker) claims agent tasks from the same database
```

- The browser only talks to the Next.js origin. `frontend/next.config.ts` rewrites `/api/v1/*` to the backend URL in the **`API_URL`** environment variable, so the session cookie is first-party. The default is `http://127.0.0.1:8000`.
- The backend and the worker are **two processes sharing one SQLite file**. Run exactly one worker. Tasks are claimed atomically and recovered after a stale heartbeat.
- Every user-owned table carries `user_id` with cascade delete. Ownership is enforced in `backend/app/api/deps.py` (`owned()` returns 404 for another user's id). A test probes every endpoint with a second account.
- Mutating requests need the header `X-Requested-With: hirecheck` and an allowed `Origin` (`FRONTEND_ORIGIN`). The frontend client in `frontend/lib/api.ts` adds the header.

### Rules the code is built around (do not weaken these)

1. **Credibility is not match.** The opportunity score (with its coverage) and the candidate match are separate things and are shown separately.
2. **Unknown is not fail.** A check that could not be completed never lowers the score as a failure. With fewer than 3 completed checks, or too little weight known, the result is "Insufficient evidence" with no score.
3. **The score is not a probability.** Never describe it as "X% genuine".
4. **Facts only.** Resume and cover-letter text may only use facts the user confirmed. The guard is `new_claims()` in `backend/app/services/resume/tailor.py`.
5. **Nothing external happens without approval.** Sending email and submitting applications go through `execute_approval`; the automation gate is re-checked at execution time. `mailto:` is always recorded as "draft opened, not sent". A hand-off to an employer site is never shown as "submitted".
6. **AI and search keys are platform keys.** They live only in the server `.env`. Users are never asked for them. Personal data goes to a cloud model only when `ALLOW_CLOUD_AI_FOR_PERSONAL_DATA` is on **and** the user opted in for that category.
7. **No passwords for mail.** Gmail is per-user OAuth. SMTP uses an app password, stored encrypted and never returned by the API.
8. **Safe fetching.** All outbound page fetches go through `backend/app/services/intake/safe_fetch.py` (public IPs only, validated redirects, size and type caps). LinkedIn and Indeed are never fetched.

### Where to start reading

| To change | Look at |
|---|---|
| Verification checks and scoring | `backend/app/services/verification/engine.py`, `domain.py`, `backend/app/rules/risk_rules.py` |
| Candidate match | `backend/app/services/matching/` |
| Resume / cover letter | `backend/app/services/resume/` |
| Email drafts and sending | `backend/app/services/outreach/` |
| The agent and approval queue | `backend/app/services/agent/pipeline.py`, `backend/app/api/v1/agent.py` |
| AI provider order, retry, fallback | `backend/app/providers/llm/` |
| Database schema | `backend/app/models/` and `backend/alembic/versions/` (add a migration for every model change; `alembic check` should report no drift) |
| Pages and data hooks | `frontend/app/`, `frontend/lib/hooks.ts` |

### First things to do

1. **Add your keys** to `.env`: `GEMINI_API_KEY` and `GEMINI_MODEL`, then `GROQ_API_KEY` and `GROQ_MODEL`. Restart the API and worker, open Settings, and confirm both providers show as configured.
2. **Run the smoke checks** in [docs/API_INTEGRATIONS.md](docs/API_INTEGRATIONS.md): verify one real listing, import one real resume, run the agent once.
3. **Optional:** install Tesseract for screenshot uploads; set `TAVILY_API_KEY` or `BRAVE_SEARCH_API_KEY` to turn the reputation and employer-identity checks from *Unknown* into real results; add Google OAuth credentials for Gmail sending.

### Known limitations

- No email verification or password reset on sign-up, in-memory rate limits (single process), and no Google sign-in. Do not expose this to the public internet as is; follow the checklist in [docs/SECURITY_AND_PRIVACY.md](docs/SECURITY_AND_PRIVACY.md).
- JavaScript-rendered career pages cannot be read, so they give *Unknown*, never *Fail*.
- An interrupted agent run restarts from the beginning (items are de-duplicated).
- Discovery runs inside the request, not as a polled background run.
- The bash scripts have not been run (only the PowerShell ones were).

### Deployment notes

- **Backend and worker need a persistent database.** SQLite lives in `backend/data/`. A host with an ephemeral filesystem (Render's free tier, serverless functions) loses every account and session on each restart, deploy and idle sleep. Either use a persistent disk, or set `DATABASE_URL` to a hosted **Postgres** (Neon, Render Postgres): `postgresql://user:password@host:5432/dbname?sslmode=require`. The schema is created by `alembic upgrade head` on start, and the whole test suite passes on Postgres (`TEST_DATABASE_URL=... pytest`).
- **Frontend can go on Vercel** (project root directory `frontend`). Set `API_URL` to the public HTTPS URL of the backend. Set the backend's `FRONTEND_ORIGIN` to the Vercel URL, `COOKIE_SECURE=true`, `APP_ENV=production`, and a real `APP_ENCRYPTION_KEY` (required outside development).
- **Single-process mode.** `RUN_WORKER_IN_PROCESS=true` runs the agent worker inside the API process, for hosts with no separate worker. Use exactly one instance.
- **Live demo:** frontend https://hirecheck-platform.vercel.app (Vercel project `hirecheck-platform`, root directory `frontend`, env var `API_URL=https://hirecheck-api.onrender.com`) and backend https://hirecheck-api.onrender.com (Render service `hirecheck-api`, auto-deploys from `master`). Redeploy the frontend with `cd frontend && vercel deploy --prod`. Provider keys are added in the Render dashboard (Environment); `FRONTEND_ORIGIN` there must equal the Vercel URL. The older, separate project at hirecheck-three.vercel.app is unrelated and untouched.
- **The demo deployment** uses [render.yaml](render.yaml) on Render's **free** tier: no persistent disk, so the database resets on every restart or redeploy, and the service sleeps when idle (the first request after a sleep takes about a minute). It is a demo, not a place to keep real data, unless you set `DATABASE_URL` to a hosted Postgres as above. For real use, move to a paid instance with a disk (the comments in `render.yaml` show the settings).
- Never commit `.env`. It is git-ignored; `.env.example` lists every key.

HireCheck is a college project (RVCE, Applied Design Thinking Lab) and a prototype.
