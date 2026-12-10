# HireCheck product audit

Audited 10 Dec 2026 against the repo (`master` at 97932e3) and production (https://hirecheck-platform.vercel.app, backend https://hirecheck-api.onrender.com). Method: code reading, the backend/frontend suites, a Playwright probe of production with a throwaway account (`frontend/e2e/prod/prod_probe.mjs`, results in `docs/audit/prod_probe_result.json`, screenshots in `docs/audit/screenshots/`), and the local fixture E2E suite. Status values: Working, Partially working, Broken, Missing, Requires external credentials, Not applicable. "Working" means exercised, not merely present in the UI.

## Headline finding: false verdicts on genuine employers
Production rated a genuine-style Tata Consultancy Services posting **"Significant concerns"** with a **Severe** flag (screenshot `desktop-verify-genuine.png`). Root causes, each reproduced by a regression test written before the fix (`backend/tests/unit/test_false_positive_regressions.py`, pre-fix result in `docs/audit/baseline_false_positives.txt`: 16 of 22 failed):

| # | Root cause | Fix |
|---|---|---|
| 1 | Keyword rules matched warnings and denials ("never share your OTP", "we never charge a fee") as scam requests. | Negation/warning-aware matching; warnings only add an info flag. Real requests still flag. |
| 2 | Employer matching compared domain to the literal name, so `tcs.com` did not match "Tata Consultancy Services". | Entity resolution (acronyms, legal names, curated alias hints). Aliases are hints only: the domain still needs DNS, site-mention and lookalike checks. No auto-approving whitelist. |
| 3 | Reputation counted any page mentioning "scam" plus the employer as adverse, including the employer's own impersonation warnings and lone anonymous complaints. | Classified into impersonation warning / allegation / grievance / neutral; syndicated copies deduped; adverse only with 2+ independent clusters or an official source. |
| 4 | Thin text became a Completeness FAIL and unknowns dragged the score into "Significant concerns". | Thin = Concern; abstain when evidence is too sparse; technical failure never becomes a fraud verdict. |
| 5 | A removed posting was treated as suspicious. | Separate Expired or Unavailable verdict. |
| 6 | One number conflated credibility, risk and coverage. | Three separate dimensions plus a plain-language explanation. |
| 7 | A real lookalike domain (e.g. `tcs-careers-india.com`) only lost points. | Lookalike of a verified employer domain raises a severe impersonation flag (found by the benchmark). |
| 8 | Non-ASCII hostnames crashed the fetcher (`UnicodeEncodeError`), swallowed as "unexpected fetch failure" (found by the benchmark). | Hosts are IDNA-encoded on the wire. |

No threshold was lowered and no company is whitelisted.

## Feature inventory
| Feature | Status | Evidence / issue | Priority |
|---|---|---|---|
| Sign-up, login, sessions, CSRF header | Working | Probe: signup and onboarding completed on prod, desktop and mobile | - |
| Per-user data isolation | Working | Integration test + E2E journey 8 | - |
| Onboarding wizard (7 steps) | Working | Probe completed it on prod | - |
| Verify: paste text / link / file / details | Working (paste exercised on prod; others by integration tests) | | - |
| Verification verdict quality | Was Broken, now fixed locally | See root causes. Production is **not yet redeployed** at time of audit | P0 |
| Reputation search | Requires external credentials | Needs a search provider key on the server; without one it returns Unknown | P1 |
| ATS readers | Working: Greenhouse, Lever, Ashby, SmartRecruiters (live shapes curl-verified). Workable not implemented (shape unverified) | | P2 |
| Evidence ledger, risk flags, AI second opinion | Working | AI review cannot change the score | - |
| Retry a failed check from the report | Partially working | Re-running the whole verification is possible; per-check retry is not implemented | P2 |
| Verification history per opportunity | Partially working | Runs are stored per opportunity; the UI shows only the latest | P2 |
| Discovery (ATS boards) | Working with configured boards | Real postings only; demo fixtures are labelled | - |
| Match + skill gap | Working | Kept separate from credibility | - |
| Resume studio (no invented facts) | Working | E2E journey 4, PDF/DOCX export | - |
| Recruiter outreach | Working with fakes; Requires external credentials (Gmail OAuth) | "Sent" only when the provider confirms; duplicate-send test | - |
| Agent workflow + approvals | Working | E2E journey 6; states persisted | - |
| Application tracker | Working | Hand-off is never "submitted" (E2E 7) | - |
| Dashboard stats | Working | From stored records | - |
| Mobile layout | Working | No horizontal overflow on any of 10 pages at Pixel 7 width | - |
| Logged-out polling | Partially working | `/auth/me` and `/approvals` return 401 repeatedly when logged out (console noise, harmless) | P3 |
| Cold start on Render free tier | Partially working | About 40 s first request after idle | P2 |
| Employer identity cache table | Missing | Cache interface exists; no DB table yet | P3 |
| Provider circuit breakers/health UI | Partially working | Router has retry, fallback and key rotation; no health dashboard | P2 |

Acceptance for each "now working" row is the test named in `docs/testing/TEST_CASES.md`.
