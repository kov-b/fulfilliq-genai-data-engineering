"""Schema and distribution drift detection against a versioned baseline.

Schema drift compares a dataset's columns and dtypes with the baseline: added,
removed, and retyped columns all fail, and an added column whose name looks like
personal data is called out separately, because that is how PII leaks into a
curated table (see synthetic incident INC-SYN-17).

Distribution drift uses the population stability index (PSI) over quantile bins
fixed from the baseline. PSI is unreliable on small samples, so a column is only
scored when both windows have at least ``min_rows`` values; otherwise the result
says the sample was too small instead of guessing.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

DRIFT_VERSION = "drift.v1.0.0"
DEFAULT_BINS = 10
DEFAULT_MIN_ROWS = 100
PSI_WARN = 0.10
PSI_FAIL = 0.25
PSI_EPSILON = 1e-4
NULL_RATE_TOLERANCE = 0.05

MONITORED_COLUMNS: dict[str, list[str]] = {
    "fact_machine_event": ["downtime_seconds", "cycle_count", "good_units"],
    "fact_fulfillment_flow": [
        "packages",
        "late_packages",
        "queue_time_seconds",
        "pick_pack_seconds",
    ],
    "fact_packaging_quality": ["inspected_units", "defect_units", "damage_score"],
}

PII_NAME_PATTERN = re.compile(
    r"(email|e_mail|phone|ssn|first_name|last_name|full_name|address|dob|birth)"
)


@dataclass
class SchemaDrift:
    dataset: str
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    retyped: dict[str, list[str]] = field(default_factory=dict)
    pii_like_added: list[str] = field(default_factory=list)

    @property
    def drifted(self) -> bool:
        return bool(self.added or self.removed or self.retyped)


@dataclass
class DistributionDrift:
    dataset: str
    column: str
    status: str  # stable | warn | drift | insufficient_sample
    psi: float | None
    baseline_rows: int
    current_rows: int
    null_rate_baseline: float | None = None
    null_rate_current: float | None = None


def logical_type(dtype: Any) -> str:
    """Map a dtype to a version-stable logical type; pandas 2 and 3 name strings differently."""
    from pandas.api import types

    if types.is_bool_dtype(dtype):
        return "boolean"
    if types.is_integer_dtype(dtype):
        return "integer"
    if types.is_float_dtype(dtype):
        return "float"
    if types.is_datetime64_any_dtype(dtype):
        return "datetime"
    if types.is_string_dtype(dtype) or types.is_object_dtype(dtype):
        return "string"
    return str(dtype)


def table_schema(df: pd.DataFrame) -> dict[str, str]:
    return {column: logical_type(dtype) for column, dtype in df.dtypes.items()}


def _filter_rows(df: pd.DataFrame) -> pd.DataFrame:
    # Rows flagged as duplicates are a separate DQ finding; keep them out of distributions.
    if "duplicate_flag" in df.columns:
        return df[~df["duplicate_flag"].astype(bool)]
    return df


def quantile_edges(values: pd.Series, bins: int = DEFAULT_BINS) -> list[float]:
    """Interior bin edges from baseline quantiles; ties collapse so every bin is non-empty."""
    clean = pd.to_numeric(values, errors="coerce").dropna()
    if clean.empty:
        return []
    quantiles = clean.quantile(np.linspace(0, 1, bins + 1)).to_numpy()
    return [float(x) for x in np.unique(quantiles)[1:-1]]


def null_rate(values: pd.Series) -> float:
    if len(values) == 0:
        return 0.0
    return round(float(pd.to_numeric(values, errors="coerce").isna().mean()), 6)


def bin_proportions(values: pd.Series, edges: list[float]) -> list[float]:
    clean = pd.to_numeric(values, errors="coerce").dropna().to_numpy()
    if clean.size == 0:
        return [0.0] * (len(edges) + 1)
    # side="left" puts a value equal to an edge in the lower bin: bins are (e[i-1], e[i]].
    index = np.searchsorted(np.asarray(edges, dtype=float), clean, side="left")
    counts = np.bincount(index, minlength=len(edges) + 1)
    return [float(c) / clean.size for c in counts]


def psi(expected: list[float], actual: list[float], epsilon: float = PSI_EPSILON) -> float:
    total = 0.0
    for e, a in zip(expected, actual, strict=True):
        e, a = max(e, epsilon), max(a, epsilon)
        total += (a - e) * math.log(a / e)
    return round(total, 6)


def build_baseline(
    tables: dict[str, pd.DataFrame],
    monitored: dict[str, list[str]] | None = None,
    bins: int = DEFAULT_BINS,
    window: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """Record each dataset's schema and, for monitored columns, baseline bin proportions."""
    monitored = monitored or MONITORED_COLUMNS
    datasets: dict[str, Any] = {}
    for name, columns in monitored.items():
        df = tables[name]
        if window is not None:
            df = df[(df["event_date"] >= window[0]) & (df["event_date"] <= window[1])]
        rows = _filter_rows(df)
        distributions = {}
        for column in columns:
            edges = quantile_edges(rows[column], bins)
            distributions[column] = {
                "edges": edges,
                "proportions": bin_proportions(rows[column], edges),
                "null_rate": null_rate(rows[column]),
            }
        datasets[name] = {
            "schema": table_schema(df),
            "rows": int(len(rows)),
            "distributions": distributions,
        }
    return {
        "version": DRIFT_VERSION,
        "bins": bins,
        "window": list(window) if window else None,
        "datasets": datasets,
    }


def detect_schema_drift(
    dataset: str, baseline_schema: dict[str, str], df: pd.DataFrame
) -> SchemaDrift:
    current = table_schema(df)
    added = sorted(set(current) - set(baseline_schema))
    return SchemaDrift(
        dataset=dataset,
        added=added,
        removed=sorted(set(baseline_schema) - set(current)),
        retyped={
            column: [baseline_schema[column], current[column]]
            for column in sorted(set(current) & set(baseline_schema))
            if current[column] != baseline_schema[column]
        },
        pii_like_added=[column for column in added if PII_NAME_PATTERN.search(column.lower())],
    )


def detect_distribution_drift(
    dataset: str,
    column: str,
    baseline: dict[str, Any],
    current_values: pd.Series,
    min_rows: int = DEFAULT_MIN_ROWS,
) -> DistributionDrift:
    current_rows = int(len(current_values))
    baseline_rows = int(baseline.get("rows", 0))
    dist = baseline["distributions"][column]
    base_nulls = float(dist.get("null_rate", 0.0))
    current_nulls = null_rate(current_values)
    if baseline_rows < min_rows or current_rows < min_rows:
        return DistributionDrift(
            dataset,
            column,
            "insufficient_sample",
            None,
            baseline_rows,
            current_rows,
            base_nulls,
            current_nulls,
        )
    score = psi(dist["proportions"], bin_proportions(current_values, dist["edges"]))
    if score >= PSI_FAIL or abs(current_nulls - base_nulls) > NULL_RATE_TOLERANCE:
        status = "drift"
    elif score >= PSI_WARN:
        status = "warn"
    else:
        status = "stable"
    return DistributionDrift(
        dataset, column, status, score, baseline_rows, current_rows, base_nulls, current_nulls
    )


def detect_drift(
    baseline: dict[str, Any],
    tables: dict[str, pd.DataFrame],
    min_rows: int = DEFAULT_MIN_ROWS,
    after: str | None = None,
) -> dict[str, Any]:
    """Compare tables (optionally only rows with event_date > ``after``) with the baseline."""
    schema_results: list[SchemaDrift] = []
    distribution_results: list[DistributionDrift] = []
    for name, spec in baseline["datasets"].items():
        if name not in tables:
            schema_results.append(SchemaDrift(dataset=name, removed=sorted(spec["schema"])))
            continue
        df = tables[name]
        schema_results.append(detect_schema_drift(name, spec["schema"], df))
        if after is not None and "event_date" in df.columns:
            df = df[df["event_date"] > after]
        rows = _filter_rows(df)
        for column in spec["distributions"]:
            values = rows[column] if column in rows.columns else pd.Series(dtype=float)
            distribution_results.append(
                detect_distribution_drift(name, column, spec, values, min_rows)
            )
    return {
        "version": DRIFT_VERSION,
        "schema": [asdict(r) | {"drifted": r.drifted} for r in schema_results],
        "distribution": [asdict(r) for r in distribution_results],
    }


def load_baseline(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_baseline(baseline: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def apply_injection(df: pd.DataFrame, injection: dict[str, Any]) -> pd.DataFrame:
    """Apply one synthetic drift injection from an eval case to a copy of ``df``."""
    out = df.copy()
    kind = injection["type"]
    column = injection.get("column")
    if kind == "none":
        return out
    if kind in {"mean_shift", "spread"}:
        values = out[column]
        factor = float(injection["factor"])
        shifted = (
            values * factor
            if kind == "mean_shift"
            else values.mean() + (values - values.mean()) * factor
        )
        # Keep integer columns integer so a value change is not also reported as a type change.
        out[column] = (
            shifted.round().astype(values.dtype)
            if pd.api.types.is_integer_dtype(values)
            else shifted
        )
    elif kind == "null_burst":
        out[column] = out[column].astype(float)
        out.loc[out.sample(frac=float(injection["fraction"]), random_state=7).index, column] = (
            np.nan
        )
    elif kind == "add_column":
        out[column] = injection.get("value", "synthetic")
    elif kind == "drop_column":
        out = out.drop(columns=[column])
    elif kind == "retype_column":
        out[column] = out[column].astype(injection["dtype"])
    else:
        raise ValueError(f"unknown drift injection {kind!r}")
    return out


def main() -> None:
    import argparse

    from fulfilliq.config import load_config
    from fulfilliq.transforms.star_schema import load_curated

    parser = argparse.ArgumentParser(description="Build a drift baseline from curated tables.")
    parser.add_argument("--curated-dir", type=Path, default=Path("data/curated"))
    parser.add_argument("--start", default="2026-11-20")
    parser.add_argument("--end", default="2026-11-26")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    cfg = load_config()
    out = args.out or Path(cfg["_root"]) / cfg["quality"]["drift_baseline"]
    baseline = build_baseline(load_curated(args.curated_dir), window=(args.start, args.end))
    write_baseline(baseline, out)
    print(out)


if __name__ == "__main__":
    main()
