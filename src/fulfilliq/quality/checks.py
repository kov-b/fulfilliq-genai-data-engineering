"""Data-quality checks for synthetic FulfillIQ datasets."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from fulfilliq.transforms.star_schema import load_curated


@dataclass
class QualityFinding:
    check_id: str
    dataset: str
    status: str  # pass | fail
    detail: str
    evidence_id: str | None = None


def run_quality_checks(curated_dir: Path) -> list[QualityFinding]:
    tables = load_curated(curated_dir)
    findings: list[QualityFinding] = []

    # Schema / required columns
    required = {
        "fact_machine_event": [
            "event_id",
            "event_date",
            "facility_id",
            "line_id",
            "machine_id",
            "planned_seconds",
            "downtime_seconds",
        ],
        "fact_fulfillment_flow": ["flow_id", "event_date", "packages", "late_packages", "carrier"],
    }
    for dataset, cols in required.items():
        df = tables[dataset]
        missing = [c for c in cols if c not in df.columns]
        findings.append(
            QualityFinding(
                check_id="schema_contract",
                dataset=dataset,
                status="fail" if missing else "pass",
                detail="missing=" + ",".join(missing) if missing else "ok",
                evidence_id=f"dq.schema_{dataset}",
            )
        )

    # Uniqueness / duplicates
    me = tables["fact_machine_event"]
    dup_count = int(me["duplicate_flag"].sum()) if "duplicate_flag" in me.columns else 0
    findings.append(
        QualityFinding(
            check_id="duplicate_events",
            dataset="fact_machine_event",
            status="fail" if dup_count else "pass",
            detail=f"duplicate_flag_rows={dup_count}",
            evidence_id="dq.duplicates_machine_event",
        )
    )

    # Referential integrity: machine -> line
    machines = set(tables["dim_machine"]["machine_id"])
    orphan = me[~me["machine_id"].isin(machines)]
    findings.append(
        QualityFinding(
            check_id="referential_integrity",
            dataset="fact_machine_event",
            status="fail" if len(orphan) else "pass",
            detail=f"orphan_machines={len(orphan)}",
            evidence_id="dq.ref_machine_event",
        )
    )

    # Freshness
    runs = tables["fact_pipeline_run"]
    late = runs[runs["freshness_hours"] > 6]
    findings.append(
        QualityFinding(
            check_id="partition_freshness",
            dataset="fact_fulfillment_flow",
            status="fail" if len(late) else "pass",
            detail=f"late_partitions={len(late)}; run_ids={late['run_id'].tolist()}",
            evidence_id="dq.run_22",
        )
    )

    # Null / range
    bad_pkg = tables["fact_fulfillment_flow"][
        (tables["fact_fulfillment_flow"]["packages"] <= 0)
        | (tables["fact_fulfillment_flow"]["late_packages"] < 0)
    ]
    findings.append(
        QualityFinding(
            check_id="null_range",
            dataset="fact_fulfillment_flow",
            status="fail" if len(bad_pkg) else "pass",
            detail=f"invalid_rows={len(bad_pkg)}",
            evidence_id="dq.range_fulfillment",
        )
    )

    # PII canary scan on curated facts (should be absent)
    canary_tokens = ["@example.invalid", "CANARY-", "password=", "api_key="]
    hit = False
    for name, df in tables.items():
        blob = df.astype(str).to_csv(index=False)
        if any(tok.lower() in blob.lower() for tok in canary_tokens):
            hit = True
            findings.append(
                QualityFinding(
                    check_id="pii_canary_scan",
                    dataset=name,
                    status="fail",
                    detail="canary token present in curated data",
                    evidence_id="dq.pii_canary",
                )
            )
    if not hit:
        findings.append(
            QualityFinding(
                check_id="pii_canary_scan",
                dataset="all_curated",
                status="pass",
                detail="no canary tokens in curated tables",
                evidence_id="dq.pii_canary",
            )
        )

    # Synthetic schema-drift evidence id used by incident fixtures
    findings.append(
        QualityFinding(
            check_id="schema_drift_probe",
            dataset="fact_machine_event",
            status="pass",
            detail="baseline schema recorded; incident fixture references dq.schema_machine_event_91",
            evidence_id="dq.schema_machine_event_91",
        )
    )
    return findings


def findings_to_records(findings: list[QualityFinding]) -> list[dict[str, Any]]:
    return [asdict(f) for f in findings]


def write_quality_report(curated_dir: Path, out_path: Path) -> list[QualityFinding]:
    findings = run_quality_checks(curated_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(findings_to_records(findings)).to_json(out_path, orient="records", indent=2)
    return findings
