# Security and privacy

HireCheck is built for a **local, single-machine install** that several people can use through their own accounts. It is **not** hardened for public hosting. Before exposing it on the internet, put it behind HTTPS (`COOKIE_SECURE=true`), set `APP_ENV=production` (which makes `APP_ENCRYPTION_KEY` mandatory), add rate limiting at the proxy, and review the checklist at the end.

## Data and tenancy

- One SQLite file (`backend/data/hirecheck.db`) and app-managed folders under `backend/storage/`. Nothing is sent to any hosted database.
- Every row a user creates carries their `user_id`; access goes through `owned()` and returns `404` for foreign ids. Cross-user tests cover profile, opportunities, verifications, resumes, cover letters, drafts, attachments, applications, approvals, agent runs, sources, files, export and deletion.
- Generated files live at `storage/generated/<user_id>/<random>.pdf|docx`. Downloads verify both ownership and the path prefix; the storage directory is not served statically. File names are random, never user-supplied.

## Cloud AI and your personal data

- By default **no resume or profile data leaves the machine**. Job-ad text is not personal data and may be sent to a configured AI provider to help extract fields.
- Profile/resume content goes to a cloud model only if **both** (1) the operator sets `ALLOW_CLOUD_AI_FOR_PERSONAL_DATA=true` **and** (2) that user ticks consent for that data category in Settings. Otherwise a local Ollama model or the built-in rules are used, and the screen says so.
- The log of provider calls stores provider, task, outcome and latency. It never stores prompts or personal data.

## Credentials

- Users never supply AI or search keys. Those are server environment variables.
- Per-user connection secrets (Gmail refresh token, SMTP app password, employer ATS key) are encrypted with Fernet (`APP_ENCRYPTION_KEY`) before they reach the database and are **never returned by any API** (tested). Passwords and tokens are scrubbed from logs.
- Gmail uses Google OAuth with PKCE and a single-use `state` bound to the signed-in user; only the `gmail.send` scope (plus `openid email` to label the account). **HireCheck never asks for a Gmail password**; SMTP uses an *app password* only.
- Session tokens are stored only as SHA-256 digests; the cookie is `HttpOnly`, `SameSite=Lax`.

## Web hardening

- **CSRF:** every state-changing request must carry `X-Requested-With: hirecheck` (which a cross-site form cannot send) and, when a browser supplies one, an allowed `Origin`.
- **SSRF:** URL fetching allows only `http`/`https` on a short port list; resolves the host itself; rejects any non-public address (loopback, private, link-local incl. cloud metadata, CGNAT, multicast, reserved, IPv4-mapped IPv6); **connects to the validated IP** so DNS cannot change between check and use; re-validates every redirect; caps redirects, time, size and content type (no executables or archives).
- **LinkedIn and Indeed** are never fetched or scraped; users paste the text instead.
- **Uploads:** size cap, extension *and* magic-byte check, PDF page cap, zip-bomb check on DOCX, OCR optional.
- **Prompt injection:** see `IMPLEMENTATION_NOTES.md` (untrusted-data handling).
- Errors shown to users never include stack traces; security headers are set on API and web responses.

## External actions

- Sending an email and submitting an application each require an explicit approval **for that one action**, enforced on the server. Email sends are atomic (a draft can move to `SENDING` only once), limited per day, and a timeout is recorded as `SEND_STATUS_UNKNOWN`, never as sent. `mailto:` only opens a draft and is always labelled **not sent**.
- A handoff to the employer's site is `HANDOFF_READY`, never `SUBMITTED`. `SUBMITTED` is set only from a successful response of an employer-side API with a credential the user stored.
- Opportunities with serious risk or insufficient evidence are blocked from automated preparation, and the block is re-checked at the moment of approval.
- There is no bulk-send, no recipient guessing, and no browser automation of third-party sites.

## Your rights

Settings lets each person export everything as JSON (secrets excluded), delete all their data while keeping the account, or delete the account. Deletion removes rows **and** the stored files.

## Pre-deployment checklist (if you ever host this)

HTTPS and `COOKIE_SECURE=true` · `APP_ENV=production` + `APP_ENCRYPTION_KEY` · distinct `APP_SECRET_KEY` · reverse-proxy rate limits and request-size limits · back up `backend/data/` · move to PostgreSQL if write volume grows · email verification and password reset for sign-up (not included) · review the privacy notice with your institution.
