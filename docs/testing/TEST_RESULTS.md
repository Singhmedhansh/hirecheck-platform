# Test results (10 Dec 2026, local, this commit)
| Suite | Result |
|---|---|
| Backend (pytest: unit + integration + benchmark gate) | 329 passed |
| Frontend unit (Vitest) | 52 passed (3 files) |
| TypeScript typecheck | clean |
| Playwright E2E on fixture server | 8 of 8 passed (journeys: signup/onboarding, verify genuine, scam held back, match + resume export, outreach approval, agent hand-off, tracker states, isolation). Migration 0003 applied on a fresh DB |
| Production probe (pre-redeploy baseline) | signup, onboarding, verify and 9 more pages worked on desktop and mobile; no horizontal overflow; 401s on `/auth/me` when logged out |
| Benchmark | see ACCURACY_EVALUATION.md |
Not run: Postgres-backed test run in this session, real Gmail sending, live search providers (no keys configured locally), 14 user journeys beyond the 8 above (discovery against live boards, settings changes and expiry/retry journeys are covered by integration tests only).
