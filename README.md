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

Create an account, complete the short setup wizard, and you are in. On *Verify opportunity* there are two clearly labelled **DEMO DATA** samples you can load (a genuine-looking listing and a scam-style message).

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
| **Gemini** (placeholder ready) | `GEMINI_API_KEY`, `GEMINI_MODEL` | Paste your key later. Model names change, so you enter one from the provider's docs. |
| **Groq** (placeholder ready) | `GROQ_API_KEY`, `GROQ_MODEL` | Fallback after Gemini. |
| OpenRouter / local Ollama | `OPENROUTER_*`, `OLLAMA_MODEL` | Optional extra fallbacks. |
| Web search | `TAVILY_API_KEY` and/or `BRAVE_SEARCH_API_KEY` | Without it, discovery uses employer boards and manual entry. |
| Gmail sending | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Each user then connects *their own* Gmail with OAuth. HireCheck never sees a password. |

Provider order, retry/fallback behaviour, and what to smoke-test first are in [docs/API_INTEGRATIONS.md](docs/API_INTEGRATIONS.md). Personal data (resume/profile) is **never** sent to a cloud AI unless the operator enables it **and** the user opts in per category.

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

HireCheck is a college project (RVCE, Applied Design Thinking Lab) and a prototype. It is built for local use and is **not** hardened for public hosting; see the deployment checklist in the security document before exposing it.
