from pathlib import Path

from fulfilliq.ingestion.generator import generate_synthetic_data
from fulfilliq.quality.checks import run_quality_checks


def test_quality_flags_injected_faults(tmp_path: Path) -> None:
    generate_synthetic_data(20261204, tmp_path)
    findings = {f.check_id: f for f in run_quality_checks(tmp_path / "curated")}
    assert findings["duplicate_events"].status == "fail"
    assert findings["partition_freshness"].status == "fail"
    assert findings["schema_contract"].status == "pass"
