# Scoring methodology
Deterministic; no model decides the score. Three separate outputs:
1. **Credibility score** (0-100 or none): weighted share of applicable checks supported. Weights (initial hypotheses, not calibrated): Official match 30, Employer identity 20, Contact consistency 15, Detail consistency 15, Reputation 10, Completeness 10, Process risk 0 (feeds risk). PASS earns full weight, CONCERN half, FAIL/UNKNOWN none; Not applicable leaves the denominator.
2. **Risk score** (0-100): flag severity points (info 0, low 8, medium 25, high 55, severe 90) plus FAIL/CONCERN weights.
3. **Evidence coverage** (%): checks completed out of applicable.

The score abstains (shown as "-") with fewer than 3 completed checks, less than 30 known weight, or under 40% known weight without a real contradiction.
Verdicts: Strongly Supported (score 80+ and listing confirmed), Likely Legitimate (60+, or 40+ with a confirmed listing and no contradiction), Caution Required, High Risk (severe flag, high flag with a weak score, or score under 40), Insufficient Evidence, Expired or Unavailable Opportunity. A severe flag always overrides the score for the user's safety.
The number is an evidence-support score, **not a calibrated probability**. Weights and cut-offs should be re-fitted on real labelled data before any production claim.
