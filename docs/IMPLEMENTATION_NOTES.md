# Implementation notes

Decisions that go beyond, or deliberately differ from, the specification. Each one says why.

## Multi-user architecture (added requirement)

HireCheck is an individual-user platform, not a shared candidate dashboard.

- Every user-owned table has a `user_id` foreign key with `ON DELETE CASCADE`. There is no default or demo user.
- Authentication is built in (scrypt password hashes, random 256-bit session tokens stored only as SHA-256 digests, `HttpOnly` + `SameSite=Lax` cookie, lock-out after 5 failed logins, other devices signed out on password change).
- **Ownership is enforced in one place**: `api/deps.py::owned()`. A record that does not exist and a record that belongs to someone else both return an identical `404`, so ids cannot be probed. `tests/integration/test_auth_and_isolation.py` drives 38 endpoints as a second user against the first user's records and asserts every one is refused.
- AI and search keys are **platform** configuration read from server environment variables. Users never enter them. What each user owns: profile, resume, preferences, Gmail OAuth connection, send approvals, application permissions.
- Google *sign-in* is not implemented (email + password only, as agreed earlier). Gmail is connected per user through Google OAuth *only* to send mail.

## Stack deviations

| Spec | Built | Why |
|---|---|---|
| Overview at `(dashboard)/page.tsx` | `/dashboard` | The root `/` is the public landing page. |
| Alembic + SQLAlchemy 2 | as specified | `render_as_batch` is on so SQLite `ALTER` works. `alembic check` runs in the test suite and fails if a model changes without a migration. |
| shadcn/ui "where useful" | small in-repo primitives (`components/ui.tsx`) | The product needs about a dozen primitives; vendoring shadcn would add a CLI, Radix and generated code for no benefit. Lucide, Recharts, React Hook Form + Zod and TanStack Query are used as specified. |
| `POST /jobs/discover` starts a run, `GET /jobs/discover/{run_id}` polls | Discovery runs **inside the request** and returns results | Reading a few boards takes seconds. The long, multi-step work (the agent) does use the background worker with persisted progress. |
| Sessions | server-side session rows, not JWT | Instant revocation, no token in JavaScript. |
| FastAPI directly called from the browser | Next.js rewrites `/api/v1/*` to the backend | Cookies stay first-party; no CORS or third-party-cookie problems; the API URL is never in the client bundle. |

## "Prepare only" mode

The spec lists *prepare-only mode (default enabled)* and also says every proposed external action goes to an approval queue. These are reconciled as:

- **Prepare only ON (default):** the agent discovers, verifies, matches and builds the resume, cover letter and answer sheet, then **stops**. No email or submission is even proposed.
- **Prepare only OFF:** the agent also *proposes* the email and the application action into the approval queue.
- In both modes **nothing external ever runs without a person approving that single action**. That gate lives in `services/applications/core.py::execute_approval` and cannot be switched off by a setting (`GET /settings` reports it as `locked`).

## Verification scoring

`services/verification/engine.py` is the authoritative definition. Summary:

- Weights 30 / 20 / 15 / 15 / 10 / 10 for the six scored checks; the seventh, *recruitment-process risk*, carries no weight but counts toward coverage (so "5 of 7 checks completed" is real).
- `PASS = 1.0`, `CONCERN = 0.5`, `FAIL = 0`. **`UNKNOWN` earns nothing but is never recorded as a failure.** `NOT_APPLICABLE` leaves the denominator.
- If fewer than three checks completed, or the completed checks carry under 30 weight, the result is **"Insufficient evidence"** with **no score**.
- A `severe` risk flag forces the verdict to *Significant concerns* regardless of the score. A confirmed official fee (amount found in the official notice, paid through the official portal, not to a person) is reported as an informational flag and does **not** raise the risk level.
- Missing reviews or a new company can never raise a score and are never scored as fraud.

## Untrusted content

Job ads, web pages, resumes and search snippets are data. They are wrapped in delimiters with a system prompt that says so; model output is schema-validated; extracted names, roles and skills are accepted only if they literally appear in the source text; and text that tries to instruct the AI ("ignore previous instructions…") is itself reported as a risk flag.

## What is not exercised against live services

No paid keys were available while building, so every external adapter is tested against recorded/mocked HTTP: Gemini, Groq, OpenRouter, Ollama, Tavily, Brave, Greenhouse, Lever, Gmail OAuth/send and SMTP. The request shapes follow each vendor's published API, but **none has been called live yet**. `docs/API_INTEGRATIONS.md` lists what to check first when you add real keys.

## Known limitations

- The agent resumes an interrupted run from the start (it does not skip items already processed); items are de-duplicated by opportunity so it is safe but repeats work.
- OCR needs Tesseract installed locally; without it screenshots return a clear "paste the text instead" message.
- Rate limits are in-memory (single process), which matches the single-worker local design.
- Email attachments are the exported PDF only (the Word file is available to download).
