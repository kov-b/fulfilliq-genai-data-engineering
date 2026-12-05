"""Deterministic synthetic fulfillment data generator."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class GenerationResult:
    seed: int
    output_dir: Path
    tables: dict[str, Path]
    content_hashes: dict[str, str]
    fault_windows: list[dict[str, Any]]


FACILITIES = [
    {"facility_id": "FAC-SEA-01", "name": "Synthetic Seattle Node", "region": "us-west"},
    {"facility_id": "FAC-DFW-02", "name": "Synthetic Dallas Node", "region": "us-central"},
]
LINES = [
    {"line_id": "LINE-3", "facility_id": "FAC-SEA-01", "name": "Line 3"},
    {"line_id": "LINE-7", "facility_id": "FAC-SEA-01", "name": "Line 7"},
    {"line_id": "LINE-1", "facility_id": "FAC-DFW-02", "name": "Line 1"},
]
MACHINES = [
    {"machine_id": "M-300", "line_id": "LINE-3", "type": "packer"},
    {"machine_id": "M-301", "line_id": "LINE-3", "type": "labeler"},
    {"machine_id": "M-700", "line_id": "LINE-7", "type": "packer"},
    {"machine_id": "M-100", "line_id": "LINE-1", "type": "packer"},
]
PRODUCTS = [
    {"product_id": "P-BOX-S", "category": "corrugate", "name": "Small Box"},
    {"product_id": "P-BOX-M", "category": "corrugate", "name": "Medium Box"},
    {"product_id": "P-MAILER", "category": "mailer", "name": "Poly Mailer"},
]
CARRIERS = ["SYN-EXPRESS", "SYN-GROUND", "SYN-LOCAL"]


def _rng(seed: int, *parts: str) -> int:
    material = f"{seed}:" + ":".join(parts)
    return int(hashlib.sha256(material.encode()).hexdigest()[:12], 16)


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_parquet(df: pd.DataFrame, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return _hash_bytes(path.read_bytes())


def generate_synthetic_data(seed: int, out_dir: Path, days: int = 14) -> GenerationResult:
    """Generate deterministic synthetic events and dimension tables."""
    raw = out_dir / "raw"
    curated = out_dir / "curated"
    raw.mkdir(parents=True, exist_ok=True)
    curated.mkdir(parents=True, exist_ok=True)

    start = date(2026, 11, 20)
    calendar_rows = []
    for i in range(days):
        d = start + timedelta(days=i)
        calendar_rows.append(
            {
                "date_key": int(d.strftime("%Y%m%d")),
                "event_date": d.isoformat(),
                "week_start": (d - timedelta(days=d.weekday())).isoformat(),
                "is_weekend": d.weekday() >= 5,
            }
        )
    dim_calendar = pd.DataFrame(calendar_rows)
    dim_facility = pd.DataFrame(FACILITIES)
    dim_line = pd.DataFrame(LINES)
    dim_machine = pd.DataFrame(MACHINES)
    dim_product = pd.DataFrame(PRODUCTS)

    machine_events: list[dict[str, Any]] = []
    fulfillment: list[dict[str, Any]] = []
    packaging: list[dict[str, Any]] = []
    returns: list[dict[str, Any]] = []
    pipeline_runs: list[dict[str, Any]] = []
    incidents: list[dict[str, Any]] = []

    # Documented fault windows (synthetic)
    fault_windows = [
        {
            "id": "fault_line3_oee_dip",
            "facility_id": "FAC-SEA-01",
            "line_id": "LINE-3",
            "start_date": "2026-11-28",
            "end_date": "2026-11-28",
            "effect": "elevated downtime and lower OEE on Line 3",
        },
        {
            "id": "fault_duplicate_machine_events",
            "facility_id": "FAC-SEA-01",
            "start_date": "2026-11-29",
            "end_date": "2026-11-29",
            "effect": "duplicate machine events injected for DQ tests",
        },
        {
            "id": "fault_late_partition",
            "dataset": "fact_fulfillment_flow",
            "start_date": "2026-12-02",
            "end_date": "2026-12-02",
            "effect": "late partition / freshness breach",
        },
    ]

    event_id = 0
    for day_offset in range(days):
        d = start + timedelta(days=day_offset)
        d_str = d.isoformat()
        for machine in MACHINES:
            base = _rng(seed, "machine", machine["machine_id"], d_str)
            planned = 3600 * 8
            downtime = 200 + (base % 400)
            if machine["line_id"] == "LINE-3" and d_str == "2026-11-28":
                downtime = 2400  # injected OEE dip
            cycles = 700 + (base % 200)
            ideal_cycle = 8
            good_units = cycles - (base % 25)
            error_code = None if downtime < 1000 else f"E{(base % 9) + 1:02d}"
            row = {
                "event_id": f"ME-{seed}-{event_id:06d}",
                "event_date": d_str,
                "facility_id": next(l["facility_id"] for l in LINES if l["line_id"] == machine["line_id"]),
                "line_id": machine["line_id"],
                "machine_id": machine["machine_id"],
                "planned_seconds": planned,
                "downtime_seconds": downtime,
                "cycle_count": cycles,
                "ideal_cycle_seconds": ideal_cycle,
                "good_units": good_units,
                "error_code": error_code,
                "duplicate_flag": False,
            }
            machine_events.append(row)
            event_id += 1
            if d_str == "2026-11-29" and machine["machine_id"] == "M-300":
                dup = dict(row)
                dup["event_id"] = f"ME-{seed}-{event_id:06d}"
                dup["duplicate_flag"] = True
                machine_events.append(dup)
                event_id += 1

        for carrier_i, carrier in enumerate(CARRIERS):
            base = _rng(seed, "fulfill", carrier, d_str)
            packages = 800 + (base % 300)
            late = 20 + (base % 40)
            if d_str >= "2026-11-24" and carrier == "SYN-EXPRESS":
                late += 35
            fulfillment.append(
                {
                    "flow_id": f"FF-{seed}-{d_str}-{carrier_i}",
                    "event_date": d_str,
                    "facility_id": "FAC-SEA-01",
                    "carrier": carrier,
                    "packages": packages,
                    "late_packages": late,
                    "queue_time_seconds": 120 + (base % 180),
                    "pick_pack_seconds": 300 + (base % 240),
                    "order_token": f"ORD-{_rng(seed, 'ord', d_str, carrier) % 10_000_000:07d}",
                    "customer_token": f"CUST-{_rng(seed, 'cust', d_str, carrier) % 1_000_000:06d}",
                }
            )

        for product in PRODUCTS:
            base = _rng(seed, "pack", product["product_id"], d_str)
            inspected = 500 + (base % 200)
            defects = 5 + (base % 20)
            packaging.append(
                {
                    "inspection_id": f"PQ-{seed}-{product['product_id']}-{d_str}",
                    "event_date": d_str,
                    "facility_id": "FAC-SEA-01",
                    "line_id": "LINE-3",
                    "product_id": product["product_id"],
                    "inspected_units": inspected,
                    "defect_units": defects,
                    "defect_type": ["crush", "seal", "label", "void"][base % 4],
                    "damage_score": round((base % 100) / 100, 2),
                    "material_usage_grams": 40 + (base % 30),
                }
            )

        base = _rng(seed, "returns", d_str)
        returns.append(
            {
                "return_id": f"RET-{seed}-{d_str}",
                "event_date": d_str,
                "facility_id": "FAC-SEA-01",
                "return_reason": ["damaged", "wrong_item", "late", "changed_mind"][base % 4],
                "processing_seconds": 600 + (base % 900),
                "packages": 10 + (base % 40),
            }
        )

        freshness_hours = 2 + (_rng(seed, "pipe", d_str) % 4)
        dq_result = "pass"
        if d_str == "2026-12-02":
            freshness_hours = 30
            dq_result = "fail_freshness"
        if d_str == "2026-11-29":
            dq_result = "fail_duplicates"
        pipeline_runs.append(
            {
                "run_id": f"RUN-{seed}-{d_str}",
                "dataset": "fact_fulfillment_flow",
                "event_date": d_str,
                "row_count": sum(r["packages"] for r in fulfillment if r["event_date"] == d_str),
                "freshness_hours": freshness_hours,
                "dq_result": dq_result,
                "cost_proxy_usd": round(0.4 + (_rng(seed, "cost", d_str) % 50) / 100, 2),
                "started_at": datetime(d.year, d.month, d.day, 1, 0, tzinfo=timezone.utc).isoformat(),
                "finished_at": datetime(d.year, d.month, d.day, 1, 20, tzinfo=timezone.utc).isoformat(),
            }
        )

    # Synthetic incidents (sanitized)
    incidents = [
        {
            "incident_id": "INC-SYN-17",
            "title": "Schema drift on machine_event upstream feed",
            "facility_scope": "FAC-SEA-01",
            "severity": "medium",
            "opened_at": "2026-11-27T08:00:00Z",
            "summary": "Upstream feed added unexpected column machine_owner_email; DQ blocked load.",
            "status": "open_synthetic",
        },
        {
            "incident_id": "INC-SYN-22",
            "title": "Freshness breach for fact_fulfillment_flow",
            "facility_scope": "FAC-SEA-01",
            "severity": "high",
            "opened_at": "2026-12-02T06:15:00Z",
            "summary": "Partition for 2026-12-02 arrived >24h late; dashboards stale.",
            "status": "open_synthetic",
        },
    ]

    tables: dict[str, Path] = {}
    hashes: dict[str, str] = {}

    framing = {
        "dim_facility": dim_facility,
        "dim_line": dim_line,
        "dim_machine": dim_machine,
        "dim_product": dim_product,
        "dim_calendar": dim_calendar,
        "fact_machine_event": pd.DataFrame(machine_events),
        "fact_fulfillment_flow": pd.DataFrame(fulfillment),
        "fact_packaging_quality": pd.DataFrame(packaging),
        "fact_returns": pd.DataFrame(returns),
        "fact_pipeline_run": pd.DataFrame(pipeline_runs),
        "fact_incident": pd.DataFrame(incidents),
    }

    for name, df in framing.items():
        path = curated / f"{name}.parquet"
        hashes[name] = _write_parquet(df, path)
        tables[name] = path
        # also dump raw jsonl sample for events
        if name.startswith("fact_"):
            raw_path = raw / f"{name}.jsonl"
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            with raw_path.open("w", encoding="utf-8") as fh:
                for rec in df.to_dict(orient="records"):
                    fh.write(json.dumps(rec, sort_keys=True) + "\n")
            hashes[f"raw:{name}"] = _hash_bytes(raw_path.read_bytes())
            tables[f"raw:{name}"] = raw_path

    meta = {
        "seed": seed,
        "generated_at_utc": "2026-12-04T00:00:00+00:00",  # fixed for deterministic manifests
        "synthetic": True,
        "fault_windows": fault_windows,
        "content_hashes": hashes,
        "notice": "Synthetic data only. Not Amazon or customer data.",
    }
    meta_path = out_dir / "generation_manifest.json"
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    hashes["generation_manifest"] = _hash_bytes(meta_path.read_bytes())
    tables["generation_manifest"] = meta_path

    return GenerationResult(
        seed=seed,
        output_dir=out_dir,
        tables=tables,
        content_hashes=hashes,
        fault_windows=fault_windows,
    )
