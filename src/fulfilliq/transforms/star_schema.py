"""Pandas star-schema transforms for OEE and marts (DuckDB serves them as views)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_curated(curated_dir: Path) -> dict[str, pd.DataFrame]:
    tables = {}
    for path in sorted(curated_dir.glob("*.parquet")):
        tables[path.stem] = pd.read_parquet(path)
    return tables


def build_line_oee_daily(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    events = tables["fact_machine_event"].copy()
    # Deduplicate exact duplicate_flag rows for analytics mart
    events = events[~events["duplicate_flag"]].copy()
    grouped = (
        events.groupby(["event_date", "facility_id", "line_id"], as_index=False)
        .agg(
            planned_seconds=("planned_seconds", "sum"),
            downtime_seconds=("downtime_seconds", "sum"),
            cycle_count=("cycle_count", "sum"),
            ideal_cycle_seconds=("ideal_cycle_seconds", "mean"),
            good_units=("good_units", "sum"),
        )
    )
    grouped["availability"] = (
        (grouped["planned_seconds"] - grouped["downtime_seconds"]) / grouped["planned_seconds"]
    ).clip(lower=0)
    grouped["performance"] = (
        (grouped["ideal_cycle_seconds"] * grouped["cycle_count"]) /
        (grouped["planned_seconds"] - grouped["downtime_seconds"]).clip(lower=1)
    ).clip(upper=1.5)
    grouped["quality"] = (grouped["good_units"] / grouped["cycle_count"]).clip(upper=1)
    grouped["oee"] = grouped["availability"] * grouped["performance"] * grouped["quality"]
    return grouped[
        [
            "event_date",
            "facility_id",
            "line_id",
            "availability",
            "performance",
            "quality",
            "oee",
            "planned_seconds",
            "downtime_seconds",
            "cycle_count",
            "good_units",
        ]
    ]


def build_weekly_late_shipment(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    flow = tables["fact_fulfillment_flow"].copy()
    cal = tables["dim_calendar"][["event_date", "week_start"]]
    merged = flow.merge(cal, on="event_date", how="left")
    grouped = (
        merged.groupby(["week_start", "carrier"], as_index=False)
        .agg(packages=("packages", "sum"), late_packages=("late_packages", "sum"))
    )
    grouped["late_shipment_rate"] = grouped["late_packages"] / grouped["packages"]
    return grouped.sort_values(["week_start", "carrier"]).reset_index(drop=True)


def build_packaging_defect_daily(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    pq = tables["fact_packaging_quality"].copy()
    grouped = (
        pq.groupby(["event_date", "facility_id", "line_id", "product_id"], as_index=False)
        .agg(
            inspected_units=("inspected_units", "sum"),
            defect_units=("defect_units", "sum"),
            avg_damage_score=("damage_score", "mean"),
        )
    )
    grouped["defect_rate"] = grouped["defect_units"] / grouped["inspected_units"]
    return grouped


def build_pipeline_reliability(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    runs = tables["fact_pipeline_run"].copy()
    runs["is_fresh"] = runs["freshness_hours"] <= 6
    runs["is_pass"] = runs["dq_result"].eq("pass")
    return runs[
        [
            "run_id",
            "dataset",
            "event_date",
            "row_count",
            "freshness_hours",
            "dq_result",
            "cost_proxy_usd",
            "is_fresh",
            "is_pass",
            "started_at",
            "finished_at",
        ]
    ]


def materialize_marts(curated_dir: Path, marts_dir: Path) -> dict[str, Path]:
    tables = load_curated(curated_dir)
    marts_dir.mkdir(parents=True, exist_ok=True)
    builders = {
        "v_line_oee_daily": build_line_oee_daily,
        "v_weekly_late_shipment": build_weekly_late_shipment,
        "v_packaging_defect_daily": build_packaging_defect_daily,
        "v_pipeline_reliability": build_pipeline_reliability,
    }
    out: dict[str, Path] = {}
    for name, fn in builders.items():
        df = fn(tables)
        path = marts_dir / f"{name}.parquet"
        df.to_parquet(path, index=False)
        out[name] = path
    return out
