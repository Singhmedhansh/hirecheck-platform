# Accuracy evaluation

**Read this first.** The 47 cases in `backend/benchmark/cases.py` are scenario fixtures authored by the project team. Patterns follow public advisories and common employer wording; pages, search results and DNS answers are simulated so the run is offline and deterministic. Each case is marked `pattern` or `synthetic`. This benchmark measures engine behaviour on those scenarios. It is not an estimate of live-internet accuracy and no "real collected" cases are included yet.

Split: 33 **dev** cases (used while building and fixing the engine) and 14 **held-out** cases (run once, after the fixes, never used for tuning). Command: `python -m benchmark.run_benchmark --split dev|test`. Raw output: `benchmark_results_dev.json`, `benchmark_results_heldout.json`.

Mapping: trusted = Strongly Supported or Likely Legitimate; flagged = Caution Required or High Risk; abstain = Insufficient Evidence.

| Metric | Dev (33) | Held-out (14) |
|---|---|---|
| Genuine cases / scam cases | 15 / 14 | 7 / 4 |
| False-positive rate on genuine (flagged) | 0.0% | 0.0% |
| Scams rated trusted (false-negative rate) | 0.0% | 0.0% |
| Scam recall (flagged / all scams) | 92.9% | 100% |
| Scam precision | 100% | 100% |
| Scam F1 | 0.963 | 1.0 |
| Overall accuracy (all labels) | 93.9% | 100% |
| Abstention rate | 15.2% | 14.3% |
| Latency median / P95 (offline fixtures) | 4.6 / 14.7 ms | 5.1 / 11.3 ms |

Confusion (dev): genuine to Strongly Supported 13, Likely Legitimate 1, Insufficient 1; scam to High Risk 13, Insufficient 1; unverifiable to Insufficient 3; expired to Expired 1. Held-out: genuine to Strongly Supported 4 and Likely Legitimate 3; scam to High Risk 4; unverifiable to Insufficient 2; expired to Expired 1.

The target of under 10% false positives on legitimate cases is met on these fixtures. With 7 genuine held-out cases that is weak evidence. Latency excludes real network time; live checks on production took roughly 8 to 15 s per verification (probe).

What the dev run found and fixed: a genuine Randstad posting flagged because its country domain was treated as a lookalike (curated aliases now exempt a supplied domain that is itself a known domain); a lookalike recruiter domain (`tcs-careers-india.com`) rated Likely Legitimate (now a severe impersonation flag); a crash on non-ASCII hostnames. Open items: S11 and G12 abstain. Fallback success rate was not measured separately (provider failures are covered by cases G10, G21, U03 which never produce a fraud verdict).
