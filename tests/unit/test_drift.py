import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fulfilliq.ingestion.generator import generate_synthetic_data
from fulfilliq.quality import drift
from fulfilliq.quality.checks import run_quality_checks
from fulfilliq.quality.drift_eval import run_drift_suite

ROOT = Path(__file__).resolve().parents[2]


def _baseline_for(values: pd.Series, extra: dict | None = None) -> dict:
    frame = pd.DataFrame({"event_date": "2026-11-20", "x": values, **(extra or {})})
    return drift.build_baseline({"t": frame}, monitored={"t": ["x"]})


def test_psi_is_zero_for_identical_and_large_for_shifted():
    rng = np.random.default_rng(1)
    base = pd.Series(rng.normal(100, 10, 5000))
    spec = _baseline_for(base)["datasets"]["t"]
    same = drift.detect_distribution_drift("t", "x", spec, pd.Series(rng.normal(100, 10, 5000)))
    shifted = drift.detect_distribution_drift("t", "x", spec, pd.Series(rng.normal(115, 10, 5000)))
    assert same.status == "stable" and same.psi < drift.PSI_WARN
    assert shifted.status == "drift" and shifted.psi > drift.PSI_FAIL


def test_bins_are_right_closed():
    assert drift.bin_proportions(pd.Series([1, 2, 3, 4]), [2.0, 3.0]) == [0.5, 0.25, 0.25]


def test_small_samples_are_not_scored():
    spec = _baseline_for(pd.Series(range(20)))["datasets"]["t"]
    result = drift.detect_distribution_drift("t", "x", spec, pd.Series(range(500, 520)))
    assert result.status == "insufficient_sample"
    assert result.psi is None


def test_null_burst_is_drift_even_when_psi_is_stable():
    rng = np.random.default_rng(2)
    spec = _baseline_for(pd.Series(rng.normal(0, 1, 2000)))["datasets"]["t"]
    current = pd.Series(rng.normal(0, 1, 2000))
    current[:200] = np.nan
    result = drift.detect_distribution_drift("t", "x", spec, current)
    assert result.psi < drift.PSI_WARN
    assert result.null_rate_current == pytest.approx(0.1)
    assert result.status == "drift"


def test_schema_drift_reports_added_removed_retyped_and_pii():
    baseline = {"event_id": "string", "units": "integer", "carrier": "string"}
    current = pd.DataFrame(
        {
            "event_id": ["a"],
            "units": [1.5],
            "machine_owner_email": ["x@example.invalid"],
            "region": ["w"],
        }
    )
    result = drift.detect_schema_drift("t", baseline, current)
    assert result.added == ["machine_owner_email", "region"]
    assert result.removed == ["carrier"]
    assert result.retyped == {"units": ["integer", "float"]}
    assert result.pii_like_added == ["machine_owner_email"]
    assert result.drifted


def test_logical_types_are_stable_across_string_dtypes():
    assert drift.logical_type(pd.Series(["a"], dtype=object).dtype) == "string"
    assert drift.logical_type(pd.Series(["a"], dtype="string").dtype) == "string"
    assert drift.logical_type(pd.Series([1]).dtype) == "integer"
    assert drift.logical_type(pd.Series([True]).dtype) == "boolean"


def test_mean_shift_keeps_integer_dtype():
    frame = pd.DataFrame({"units": [10, 20, 30]})
    out = drift.apply_injection(frame, {"type": "mean_shift", "column": "units", "factor": 1.5})
    assert out["units"].tolist() == [15, 30, 45]
    assert out["units"].dtype == frame["units"].dtype


def test_quality_checks_include_drift_with_incident_evidence_id(tmp_path: Path) -> None:
    generate_synthetic_data(20261204, tmp_path)
    findings = run_quality_checks(tmp_path / "curated")
    schema = {f.dataset: f for f in findings if f.check_id == "schema_drift"}
    assert schema["fact_machine_event"].status == "pass"
    assert schema["fact_machine_event"].evidence_id == "dq.schema_machine_event_91"
    distribution = [f for f in findings if f.check_id == "distribution_drift"]
    assert distribution and all(f.detail.startswith("skipped:") for f in distribution)


def test_quality_checks_fail_closed_without_baseline(tmp_path: Path) -> None:
    generate_synthetic_data(20261204, tmp_path)
    findings = run_quality_checks(tmp_path / "curated", baseline_path=tmp_path / "missing.json")
    drift_rows = [f for f in findings if f.check_id == "schema_drift"]
    assert [f.status for f in drift_rows] == ["fail"]


def test_committed_baseline_matches_generator(tmp_path: Path) -> None:
    generate_synthetic_data(20261204, tmp_path)
    from fulfilliq.transforms.star_schema import load_curated

    rebuilt = drift.build_baseline(
        load_curated(tmp_path / "curated"), window=("2026-11-20", "2026-11-26")
    )
    committed = drift.load_baseline(ROOT / "eval" / "baselines" / "drift_baseline.v1.0.0.json")
    assert json.loads(json.dumps(rebuilt, sort_keys=True)) == committed


def test_drift_eval_suite_passes_every_case():
    cases = [
        json.loads(line)
        for line in (ROOT / "eval" / "datasets" / "drift_eval.jsonl").read_text().splitlines()
        if line.strip()
    ]
    rows, metrics = run_drift_suite(cases, 20261204)
    assert [r["id"] for r in rows if not r["pass"]] == []
    assert metrics["drift_false_alarm"]["n"] == 0
    assert metrics["drift_detection_recall"]["n"] == metrics["drift_detection_recall"]["d"]
