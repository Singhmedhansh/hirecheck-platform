# Verification engine
Pipeline (`backend/app/services/verification/`): intake and extraction, entity resolution (`entity.py`), official vacancy match (ATS readers or the employer's careers page), domain intelligence (DNS, site content, RDAP, lookalike/IDN/homoglyph detection), recruiter contact check, reputation classification (`reputation.py`), text risk rules (`rules/risk_rules.py`, negation-aware), completeness, then deterministic scoring. An optional AI second opinion can add flagged quotes but never changes the score.

Evidence ledger: every finding is an item with check, source URL, tier (1 official to 5 submitted text), retrieval time, supports/contradicts, fetch status. Check status: PASS, CONCERN, FAIL, UNKNOWN, NOT_APPLICABLE (UI: Supported, Concern, Contradicted, Unknown, Not applicable).

Rules that matter:
- Unknown is never a failure. A provider or network failure yields Unknown and, if coverage is thin, "Insufficient Evidence".
- Warnings and denials in text ("we never ask for money") are not requests; only an info flag is added.
- Alias table (`app/data/employer_aliases.json`) supplies *candidate* domains. They still need DNS and site-mention corroboration, and a supplied domain that imitates a known one fails.
- A lookalike domain of a verified employer is a severe impersonation flag even if the vacancy is real.
- Reputation: an employer's impersonation warning is not employer fraud; one anonymous complaint is inconclusive; duplicates count once; adverse needs 2+ independent clusters or an official source.
- Closed or removed postings are "Expired or Unavailable", not suspicious.
SSRF protection: `SafeFetcher` resolves once, rejects private ranges, pins the IP, caps size, re-validates every redirect.
