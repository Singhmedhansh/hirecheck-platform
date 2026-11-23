# Build status

Last updated 23 Nov 2026. This file states what is **verified**, what is **implemented but only tested against mocks**, and what is **missing**. Nothing is marked done unless a test or a run backs it.

## Test results (actually run)

| Suite | Command | Result |
|---|---|---|
| Backend unit + integration | `cd backend && .venv/Scripts/python -m pytest -q` | **248 passed**, 0 failed (unit + integration, ~55 s) |
| Frontend component/page tests | `cd frontend && npm test` | **44 passed**, 0 failed (3 files) |
| End-to-end (Playwright, own UI only) | `cd frontend && npm run e2e` | **8 passed**, 0 failed (full signup → onboarding → verify → resume → email approval → agent → hand-off → tracker, plus cross-account isolation) |
| Frontend typecheck / lint / production build | `npm run typecheck`, `npx eslint .`, `npm run build` | clean / clean / 15 routes built |
| Migration from an empty database | in the backend suite (`test_platform.py`) | passes; `alembic check` reports no model/migration drift |

All external HTTP in the automated suites is mocked or fixture-served. **No test needs a network connection or a paid key.**

## Milestones

| # | Milestone | Status |
|---|---|---|
| 0 | Foundation: monorepo, env config, FastAPI health, SQLite (WAL, FKs), SQLAlchemy models, Alembic, Next.js shell, setup/start scripts | Done |
| 1 | Profile and file ingestion: profile CRUD with confirmation state and provenance, PDF/DOCX resume import into a *review draft*, upload validation | Done |
| 2 | Intake and verification: text / link / PDF / DOCX / screenshot (OCR optional) / manual; SSRF-safe fetch; structured extraction; deterministic risk rules; seven checks; evidence ledger; score + coverage; report UI | Done |
| 3 | Providers: LLM router (Ollama, Gemini, Groq, OpenRouter) with retry/repair/fallback/consent gate; Tavily/Brave search with cache; Greenhouse/Lever readers; provider-status UI | Done (adapters tested against mocks only; see below) |
| 4 | Matching and skill gap: weighted deterministic match, unknowns kept visible, learning path | Done |
| 5 | Resume Studio: fact-only tailoring with no-invention guard, review gate, DOCX + PDF export, versions, cover letters | Done |
| 6 | Outreach: drafts, Gmail OAuth (PKCE, single-use state), SMTP app password, `mailto:` (always "not sent"), approval + atomic once-only send, daily limit, unknown-status reconciliation | Done (live Gmail/SMTP not exercised) |
| 7 | Agent and approvals: SQLite task queue + worker, persisted per-job steps, cancel, risk/evidence gate, approval queue | Done |
| 8 | Applications and tracker: hand-off vs API submission vs user-confirmed, board/list, follow-ups, timeline, duplicate warning, authorised ATS submission interface | Done (live ATS submission not exercised) |
| 9 | QA and polish: tests, lint/typecheck, docs, privacy controls (export / delete), responsive UI | Done; see limitations |
| + | Multi-user requirement: accounts, per-user data, ownership checks, cross-user isolation tests, onboarding wizard, per-user Gmail, platform-only AI keys, export/delete account | Done |

## Implemented but only verified against mocks

Gemini, Groq, OpenRouter, Ollama, Tavily, Brave, Greenhouse/Lever (read and submit), Gmail OAuth/send, SMTP. The request shapes follow each vendor's documented API. **None has been called live**, because no keys or accounts were available. Treat first use of each as a smoke test (checklist in `docs/API_INTEGRATIONS.md`).

## Known limitations (not hidden)

- **Not hardened for public hosting.** Local, single-machine design. There is no email verification or password-reset flow for sign-up.
- **Google sign-in is not implemented** (email + password only). Gmail is connected per user *only* to send mail.
- **OCR** needs Tesseract installed locally; on this machine it is not installed, so screenshot upload returns a clear "paste the text" message (tested). The OCR path itself has not been run here.
- **Live web verification is shallow by design.** Official-page matching reads `/careers` and `/jobs` on a claimed domain, public ATS boards, and (if a search key exists) search results. JavaScript-rendered career pages cannot be read, so they yield *Unknown*, never *Fail*.
- **Reputation and employer-identity checks** are only as good as the configured search provider; without one they are *Unknown*.
- **The agent restarts an interrupted run from the beginning** (safe, items are de-duplicated, but work repeats).
- Discovery runs inside the request rather than as a polled background run (see implementation notes).
- Rate limits are in-memory (single process).
- A drafted email's attachments are the exported PDFs only.
- Phone/tablet layouts were reviewed from automated Playwright captures at 390, 820 and 1440 px (no horizontal overflow on any page), not on physical devices.
- The Windows scripts (`setup.ps1`, `start-dev.ps1`) were run for real; the bash scripts (`setup.sh`, `start-dev.sh`) were written but **not run** (no macOS/Linux machine here).

## What to do next

1. Add real keys and run the smoke checks in `docs/API_INTEGRATIONS.md`.
2. Install Tesseract and test a real screenshot.
3. Before any hosting: HTTPS, `APP_ENV=production`, email verification and password reset, reverse-proxy rate limits.

## Bugs the real-browser and real-run checks caught (all fixed)

These were found by the E2E run, the screenshots, or running the scripts, not by the unit tests, which is why those checks matter:

- Job-type and work-mode button groups were wrapped in a `<label>`, so screen readers announced the first button as "Job types full-time part-time contract freelance".
- Every timestamp was shifted by the viewer's timezone (SQLite returns zone-less UTC; the browser read it as local). "Started 5 h ago" for a run that had just started.
- The approval queue could show *empty* for up to 15 s after the agent finished, because a cached empty list was reused. Queues now refetch on open.
- The agent's worker held a database write lock across network calls, which could block the API (including the Cancel button). It now commits before every network await.
- `alembic upgrade` created the tables but did not record the migration revision.
- The Windows setup script died at the database step: PowerShell 5.1 treats a native tool's normal stderr output as fatal.
- A short domain such as `acme-careers.com` was not recognised as a look-alike of `acme.com`.
- On phones, the Outreach form was wider than the screen.
