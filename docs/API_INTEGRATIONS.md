# API integrations

Everything is optional. With all of it blank, verification (rule engine), profile, matching, resume/cover-letter templates, tracker, approval queue, the agent (on fixture/board data) and `mailto:` drafts all work.

**Status honesty:** these adapters are covered by tests against mocked HTTP. **Groq (`qwen/qwen3.8-27b`) and Gemini (`gemini-3.5-flash-lite`, plus `gemini-2.5-flash` for search) were exercised live on 2026-11-24**: model listing, the AI review of job ads, and Google Search grounding. The others have not been. After adding a key, run the smoke checks in the right-hand column and read *Settings → Platform services → Recent provider activity*.

| Integration | Where to set it | What it adds | First live check |
|---|---|---|---|
| **Gemini** | `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_SEARCH_MODEL` | AI review fallback, extraction help, and web search through Google Search grounding | Upload a resume with consent on; activity log should show `llm/gemini ok` |
| **Groq** | `GROQ_API_KEY`, `GROQ_MODEL` | Fallback LLM | Temporarily remove Gemini and repeat |
| **OpenRouter** | `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | Extra fallback | as above |
| **Ollama** (local) | `OLLAMA_MODEL` (and a running Ollama) | Private on-device AI | Settings shows it *Reachable* |
| **Tavily / Brave** | `TAVILY_API_KEY`, `BRAVE_SEARCH_API_KEY` | Web search for reputation and discovery | Verify an employer: *Reputation* moves from Unknown to a result |
| **Greenhouse / Lever (read)** | none — users add a board token or site name | Official job-board listings | Discover → add a real board → search |
| **Greenhouse / Lever (submit)** | user stores an employer API key in Settings | Real API submission | Only with an authorised employer account and a test posting |
| **Gmail** | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Each user connects their own account to send | Settings → Connect Gmail |
| **SMTP** | each user, in Settings | Send via an app password | *Test sign-in* button |

## How the AI is used to check a listing

Every verification sends the ad text to the first available model (`LLM_PROVIDER_ORDER`) as an **AI second opinion** (`backend/app/services/verification/ai_review.py`). It looks for scam wording the regular-expression rules miss, such as a "company-approved laptop kit" you must buy, payment forwarding, or being moved to Telegram.

- The ad is untrusted data, wrapped in delimiters. Instructions inside it are ignored.
- Every signal must quote the ad **word for word**. A quote that is not in the text is discarded (and counted), so the model cannot invent evidence.
- Signals become ordinary risk flags with an `AI_` code, marked *heuristic* and *AI-assisted* in the page. They are capped at *medium*, except money and credential requests, which may be *high*. The AI can never produce *severe*.
- **It cannot change the score or any check.** It only adds flags and a short summary. The summary is blanked if it gives a verdict ("this is a scam") or a percentage.
- Job ads are public text, so this does not need the personal-data consent used for resumes.
- If no model is available the report says so and the built-in rules still run. Unknown is never a failure.

## Several keys per provider

Any `*_API_KEY` may hold several keys separated by commas. They are used in rotation. A key that is rejected (401/403) is skipped for an hour, and one that is rate limited for about 30 seconds, then the next key is tried within the same request. Groq's free tier allows about 1000 requests a day per key, so extra keys add real capacity. Health checks and logs never show key values.

## Why these models

Chosen by running every candidate on the same nine labelled ads (five scams, including subtle ones the rules miss, and four genuine listings), through the real `ai_review` code:

| Model | Valid replies | Scams caught by AI alone | False alarms on genuine ads | Median latency |
|---|---|---|---|---|
| **Groq `qwen/qwen3.8-27b`** (primary) | 9/9 | 5/5 | 0/4 | 1.4 s |
| **Gemini `gemini-3.5-flash-lite`** (fallback) | 9/9 | 5/5 | 0/4 | 2.0 s |
| Gemini `gemini-3.1-flash-lite` | 9/9 | 5/5 | 0/4 | 5.3 s (24 s worst) |
| Gemini `gemini-3.5-flash` | 9/9 | 5/5 | 0/4 | 12.9 s |
| Groq `openai/gpt-oss-20b` | 9/9 | 5/5 | 1/4 | 1.2 s |
| Groq `openai/gpt-oss-120b` | 9/9 | 4/5 | 1/4 | 1.5 s (one invented quote) |
| Gemini `gemini-2.5-flash` / `-flash-lite` | not comparable | | | free-tier quota (20/day) / retired for new keys |

This is a small sample. Re-run it (and add real ads) before relying on the numbers, and when you change models.

## Web search without Tavily or Brave

If `tavily` and `brave` are not keyed, `SEARCH_PROVIDER_ORDER` falls through to `gemini`: Gemini answers with Google Search grounding and HireCheck uses the pages it cites (the redirect links are resolved to the real page address, one request to Google, never to the page). Results are leads, never proof, like any search hit.

**Quota:** on a free Google key only `gemini-2.5-flash` allowed grounding when tested, at about **20 requests a day**, and one verification can use up to three. Results are cached for `SEARCH_CACHE_SECONDS` (12 h). When the quota is gone, the web checks show *Unknown* with a plain note, and listings whose checks mostly could not run read *Insufficient evidence*, never *Significant concerns*. For steady use add a Tavily key (free tier: 1000 searches a month) or enable billing on the Google project.

## Model names are configuration, never code

`GEMINI_MODEL`, `GROQ_MODEL`, `OPENROUTER_MODEL` and `OLLAMA_MODEL` have no defaults. A provider whose model is blank is treated as *not configured* and skipped. Look up a currently available model in the provider's documentation and paste it in.

## Fallback behaviour (what users see)

- Order comes from `LLM_PROVIDER_ORDER`. For each provider: not configured → skipped; timeout, 429 or 5xx → **one** retry with exponential backoff, jitter and `Retry-After` (capped at 5 s) → next provider; 401/403 → marked unavailable and skipped (not retried); invalid or schema-violating JSON → **one** repair request, then next provider.
- If every provider fails or none is permitted for that data, a typed *degraded* result is returned and the **built-in rules/templates are used**, with a visible note. Failures never surface as errors.
- Search: configured order, cached for `SEARCH_CACHE_SECONDS`, `Retry-After` honoured, and a plain explanation when no provider works. Search hits are labelled *leads, not proof*.

## Gmail OAuth setup

1. Google Cloud Console → create a project → enable the **Gmail API**.
2. OAuth consent screen (External; add yourselves as test users while in testing).
3. Credentials → **OAuth client ID** → *Web application*. Authorised redirect URI: `http://127.0.0.1:3000/api/v1/outreach/google/callback`.
4. Put the client id and secret in `.env`, restart the API. Each user then clicks *Connect Gmail*. Scope requested: `gmail.send` (plus `openid email`).

## Employer-side submission

Greenhouse submission needs an employer **Job Board API key**; Lever needs a key generated by an account **Super Admin**. An ordinary candidate does not have either, so by default every application ends in an **official-site handoff** with a ready pack. Use submission only with a posting you are authorised to apply to or a test board.
