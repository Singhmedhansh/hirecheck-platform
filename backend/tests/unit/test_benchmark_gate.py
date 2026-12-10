"""Guards the benchmark: genuine opportunities must not be flagged, and scams must not be trusted (dev split only)."""
import asyncio

from benchmark.cases import CASES
from benchmark.run_benchmark import metrics, run_case


def test_dev_split_false_positive_rate_under_10_percent_and_no_scam_is_trusted():
    rows = [asyncio.run(run_case(c)) for c in CASES if c["split"] == "dev"]
    m = metrics(rows)
    assert m["false_positive_rate_on_genuine"] <= 0.10
    assert m["false_negative_rate_on_scam"] == 0
