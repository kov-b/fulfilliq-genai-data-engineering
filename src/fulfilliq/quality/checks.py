"""Data-quality checks for synthetic FulfillIQ datasets."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from fulfilliq.config import load_config
from fulfilliq.quality.drift import detect_drift, load_baseline
from fulfilliq.transforms.star_schema import load_curated

# Incident fixtures cite this id for schema drift on the machine-event feed.
SCHEMA_EVIDENCE_IDS = {"fact_machine_event": "dq.schema_machine_event_91"}


@dataclass
class QualityFinding:
    check_id: str
    dataset: str
    status: str  # pass | fail
    detail: str
    evidence_id: str | None = None


def run_quality_checks(
    curated_dir: Path, baseline_path: Path | None = None
) -> list[QualityFinding]:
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

    findings.extend(drift_findings(tables, baseline_path))
    return findings


def drift_findings(
    tables: dict[str, pd.DataFrame], baseline_path: Path | None = None
) -> list[QualityFinding]:
    """Schema and PSI drift against the versioned baseline; a missing baseline fails closed."""
    cfg = load_config()
    path = baseline_path or Path(cfg["_root"]) / cfg["quality"]["drift_baseline"]
    if not path.exists():
        return [
            QualityFinding(
                check_id="schema_drift",
                dataset="all_monitored",
                status="fail",
                detail=f"drift baseline missing: {path.name}",
                evidence_id="dq.drift_baseline",
            )
        ]
    baseline = load_baseline(path)
    window = baseline.get("window") or [None, None]
    min_rows = int(cfg["quality"]["drift_min_rows"])
    result = detect_drift(baseline, tables, min_rows=min_rows, after=window[1])
    findings: list[QualityFinding] = []
    for item in result["schema"]:
        parts = [
            f"{key}={','.join(item[key]) if isinstance(item[key], list) else item[key]}"
            for key in ("added", "removed", "retyped", "pii_like_added")
            if item[key]
        ]
        findings.append(
            QualityFinding(
                check_id="schema_drift",
                dataset=item["dataset"],
                status="fail" if item["drifted"] else "pass",
                detail="; ".join(parts) if parts else f"matches baseline {baseline['version']}",
                evidence_id=SCHEMA_EVIDENCE_IDS.get(
                    item["dataset"], f"dq.schema_drift_{item['dataset']}"
                ),
            )
        )
    for item in result["distribution"]:
        if item["status"] == "insufficient_sample":
            detail = (
                f"skipped: {item['current_rows']} current / {item['baseline_rows']} baseline rows,"
                f" PSI needs {cfg['quality']['drift_min_rows']}"
            )
        else:
            detail = (
                f"psi={item['psi']:.4f} {item['status']}; null_rate "
                f"{item['null_rate_baseline']:.3f}->{item['null_rate_current']:.3f}"
            )
        findings.append(
            QualityFinding(
                check_id="distribution_drift",
                dataset=f"{item['dataset']}.{item['column']}",
                status="fail" if item["status"] == "drift" else "pass",
                detail=detail,
                evidence_id=f"dq.psi_{item['dataset']}.{item['column']}",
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
