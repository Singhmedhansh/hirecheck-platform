"""Run the labelled benchmark through the real verification engine, offline.

    python -m benchmark.run_benchmark [--split dev|test|all] [--out docs/testing/benchmark_results_<split>.json]

The held-out `test` split must only be run for the final report, never while tuning rules.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

from app.providers.search.base import SearchResult
from app.services.verification.engine import OpportunityInput, verify_opportunity
from benchmark.cases import CASES
from tests.helpers import FakeDns, ats_client, deps, html_page, search_router, web

TRUSTED = {"Strongly Supported", "Likely Legitimate"}
FLAGGED = {"High Risk", "Caution Required"}
ABSTAIN = {"Insufficient Evidence"}
EXPIRED = {"Expired or Unavailable Opportunity"}


def _ashby_extra(req: httpx.Request):
    if "api.ashbyhq.com/posting-api/job-board/initech" in str(req.url):
        return httpx.Response(200, json={"jobs": [{"id": "aaaa1111-0000-4000-8000-000000000002", "title": "Platform Engineer", "location": "Remote", "jobUrl": "https://jobs.ashbyhq.com/initech/aaaa1111-0000-4000-8000-000000000002",
                                                  "descriptionPlain": "Build the platform. Requirements: Python, Kubernetes, SQL.", "isListed": True}]})
    return None


def build_deps(fx: dict):
    routes = {}
    for host, pages in (fx.get("sites") or {}).items():
        for path, (title, body) in pages.items():
            routes[f"{host}{path}"] = (200, "text/html", html_page(title, body))
    routes["rdap.org/*"] = (404, "application/json", "{}")
    dns_a = {d: [] for d in fx.get("dns_dead", [])}
    dns_a.update({d: None for d in fx.get("dns_timeout", [])})
    s = fx.get("search")
    if s == "fail":
        search = search_router(fail="server")
    elif s:
        search = search_router([SearchResult(t, u, snip, "fake") for t, u, snip in s])
    else:
        search = search_router([])
    ats = ats_client(extra=_ashby_extra) if fx.get("ats") else None
    return deps(fetcher=web(routes), search=search, dns=FakeDns(a=dns_a), ats_client=ats)


async def run_case(case: dict) -> dict:
    t0 = time.perf_counter()
    rep = await verify_opportunity(OpportunityInput(**case["input"]), build_deps(case["fixtures"]))
    return {"id": case["id"], "label": case["label"], "split": case["split"], "provenance": case["provenance"], "note": case["note"], "verdict": rep.verdict,
            "score": rep.score, "risk_score": rep.risk_score, "coverage_pct": rep.coverage_pct, "risk_level": rep.risk_level, "availability": rep.availability,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "explanation": rep.explanation}


def outcome(r: dict) -> str:
    v, lab = r["verdict"], r["label"]
    if lab == "genuine":
        return "correct" if v in TRUSTED else ("abstained" if v in ABSTAIN or v in EXPIRED else "false_positive")
    if lab == "scam":
        return "correct" if v in FLAGGED else ("abstained" if v in ABSTAIN else "false_negative")
    if lab == "expired":
        return "correct" if v in EXPIRED else ("abstained" if v in ABSTAIN else "wrong")
    # unverifiable: correct = abstain or low-confidence; wrong = confidently trusted or called high risk
    return "correct" if v in ABSTAIN or v == "Caution Required" or v == "Likely Legitimate" else "wrong"


def metrics(rows: list[dict]) -> dict:
    for r in rows:
        r["outcome"] = outcome(r)
    g = [r for r in rows if r["label"] == "genuine"]
    s = [r for r in rows if r["label"] == "scam"]
    tp = sum(r["verdict"] in FLAGGED for r in s)
    fp = sum(r["verdict"] in FLAGGED for r in g)
    fn = len(s) - tp - sum(r["verdict"] in ABSTAIN for r in s)
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / len(s) if s else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else None
    lat = sorted(r["latency_ms"] for r in rows)
    conf = Counter((r["label"], r["verdict"]) for r in rows)
    return {
        "n": len(rows), "genuine": len(g), "scam": len(s),
        "accuracy_all": round(sum(r["outcome"] == "correct" for r in rows) / len(rows), 3) if rows else None,
        "false_positive_rate_on_genuine": round(fp / len(g), 3) if g else None,
        "false_negative_rate_on_scam": round(sum(r["verdict"] in TRUSTED for r in s) / len(s), 3) if s else None,
        "scam_recall": round(rec, 3) if rec is not None else None,
        "scam_precision": round(prec, 3) if prec is not None else None,
        "scam_f1": round(f1, 3) if f1 is not None else None,
        "abstention_rate": round(sum(r["verdict"] in ABSTAIN for r in rows) / len(rows), 3) if rows else None,
        "latency_ms_median": statistics.median(lat) if lat else None,
        "latency_ms_p95": lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else None,
        "confusion": {f"{lab} -> {v}": n for (lab, v), n in sorted(conf.items())},
        "misses": [{"id": r["id"], "label": r["label"], "verdict": r["verdict"], "outcome": r["outcome"], "note": r["note"]} for r in rows if r["outcome"] in ("false_positive", "false_negative", "wrong")],
    }


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    cases = [c for c in CASES if a.split == "all" or c["split"] == a.split]
    rows = [await run_case(c) for c in cases]
    m = metrics(rows)
    print(json.dumps(m, indent=2))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"split": a.split, "metrics": m, "cases": rows}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
