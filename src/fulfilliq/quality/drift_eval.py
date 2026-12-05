"""Drift evaluation suite: inject known drift into a held-out window and score detection.

The generator writes ``HISTORY_DAYS`` days. The first half is the baseline window and the
second half is the "current" window, large enough for PSI (about 180-240 rows per table).
Each eval case applies one injection to the current window and checks whether the
detector flags it (or, for controls, stays quiet across every monitored dataset).
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import pandas as pd

from fulfilliq.ingestion.generator import generate_synthetic_data
from fulfilliq.quality.drift import apply_injection, build_baseline, detect_drift
from fulfilliq.transforms.star_schema import load_curated

HISTORY_DAYS = 120


def build_windows(
    seed: int, days: int = HISTORY_DAYS
) -> tuple[dict[str, Any], dict[str, pd.DataFrame]]:
    with tempfile.TemporaryDirectory() as tmp:
        generate_synthetic_data(seed, Path(tmp), days=days)
        tables = load_curated(Path(tmp) / "curated")
    dates = sorted(tables["fact_machine_event"]["event_date"].unique())
    cutoff = dates[len(dates) // 2 - 1]
    baseline = build_baseline(tables, window=(dates[0], cutoff))
    current = {
        name: df[df["event_date"] > cutoff].reset_index(drop=True)
        for name, df in tables.items()
        if name in baseline["datasets"]
    }
    return baseline, current


def score_case(
    case: dict[str, Any], baseline: dict[str, Any], current: dict[str, pd.DataFrame]
) -> dict[str, Any]:
    tables = dict(current)
    target = case["dataset"]
    if target != "all":
        tables[target] = apply_injection(current[target], case["injection"])
    result = detect_drift(baseline, tables)

    def in_scope(dataset: str) -> bool:
        return target == "all" or dataset == target

    schema_hits = [s for s in result["schema"] if in_scope(s["dataset"]) and s["drifted"]]
    column = case["injection"].get("column")
    dist_hits = [
        d
        for d in result["distribution"]
        if in_scope(d["dataset"])
        and d["status"] == "drift"
        and (target == "all" or d["column"] == column)
    ]
    # Controls must be quiet everywhere, not just on one column.
    any_alarm = bool(schema_hits) or any(
        d["status"] == "drift" for d in result["distribution"] if in_scope(d["dataset"])
    )
    if case["expected"] == "drift":
        # The injected change must be caught by the check it targets, not as a side effect.
        detected = bool(schema_hits if case.get("expected_check") == "schema" else dist_hits)
    else:
        detected = any_alarm
    pii_flagged = any(s["pii_like_added"] for s in schema_hits)
    passed = detected == (case["expected"] == "drift")
    if "expect_pii_flag" in case:
        passed = passed and pii_flagged == case["expect_pii_flag"]
    return {
        "id": case["id"],
        "capability": "drift",
        "split": case.get("split"),
        "expected": case["expected"],
        "detected": detected,
        "schema_hits": [
            {k: s[k] for k in ("dataset", "added", "removed", "retyped")} for s in schema_hits
        ],
        "distribution_hits": [
            {k: d[k] for k in ("dataset", "column", "psi", "null_rate_current")} for d in dist_hits
        ],
        "pii_flagged": pii_flagged,
        "pass": passed,
    }


def run_drift_suite(
    cases: list[dict[str, Any]], seed: int
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    baseline, current = build_windows(seed)
    rows = [score_case(case, baseline, current) for case in cases]
    drift_cases = [r for r in rows if r["expected"] == "drift"]
    quiet_cases = [r for r in rows if r["expected"] == "no_drift"]
    pii_cases = [(r, c) for r, c in zip(rows, cases, strict=True) if "expect_pii_flag" in c]
    metrics = {
        "drift_detection_recall": {
            "n": sum(r["detected"] for r in drift_cases),
            "d": len(drift_cases),
        },
        "drift_false_alarm": {"n": sum(r["detected"] for r in quiet_cases), "d": len(quiet_cases)},
        "pii_column_flag_accuracy": {
            "n": sum(r["pii_flagged"] == c["expect_pii_flag"] for r, c in pii_cases),
            "d": len(pii_cases),
        },
        "drift_window_rows": {name: int(len(df)) for name, df in current.items()},
    }
    return rows, metrics
