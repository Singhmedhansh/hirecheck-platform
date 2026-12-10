# Known limitations (stated plainly)
- Benchmark cases are authored scenario fixtures (patterns from public advisories, simulated pages and search results). Results show engine behaviour on those scenarios, not accuracy on the live internet. 47 cases is too few for statistical claims; the 14-case held-out split cannot support a confidence interval tighter than roughly plus or minus 25 points.
- One dev scam case (S11, two independent complaints) abstains as Insufficient Evidence rather than Caution Required; one genuine dev case (G12) abstains because nothing external could be confirmed.
- Weights and thresholds are hypotheses, never calibrated against real outcomes.
- Search-dependent checks need a provider key on the server; without it reputation is Unknown.
- Workable ATS is not supported. Not every employer exposes a public ATS.
- Alias table covers 26 employers; others rely on DNS, site and search evidence.
- No per-check retry button, no verification history list UI, no provider health dashboard, no employer identity cache table yet.
- Render free tier cold start (about 40 s) and ephemeral disk unless Postgres is configured.
- Gmail sending needs the user's OAuth consent and a configured Google client; not exercised against real Gmail here.
