"""Local DuckDB analytics sandbox over Parquet marts."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb


ALLOWED_VIEWS = {
    "analytics.v_weekly_late_shipment": "v_weekly_late_shipment",
    "analytics.v_line_oee_daily": "v_line_oee_daily",
    "analytics.v_packaging_defect_daily": "v_packaging_defect_daily",
    "analytics.v_pipeline_reliability": "v_pipeline_reliability",
}


@dataclass
class QueryAdapterSpy:
    """Records whether the engine was asked to execute SQL."""

    submissions: list[str] = field(default_factory=list)

    @property
    def submission_count(self) -> int:
        return len(self.submissions)


class DuckDBSandbox:
    def __init__(self, marts_dir: Path, spy: QueryAdapterSpy | None = None) -> None:
        self.marts_dir = Path(marts_dir)
        self.spy = spy or QueryAdapterSpy()
        self.con = duckdb.connect(database=":memory:")
        self._register_views()

    def _register_views(self) -> None:
        self.con.execute("CREATE SCHEMA IF NOT EXISTS analytics")
        for qualified, filename in ALLOWED_VIEWS.items():
            path = self.marts_dir / f"{filename}.parquet"
            if not path.exists():
                raise FileNotFoundError(f"Missing mart parquet: {path}")
            view_name = qualified.split(".", 1)[1]
            # DuckDB rejects prepared params in CREATE VIEW; path is local/controlled.
            path_sql = str(path).replace("'", "''")
            self.con.execute(
                f"CREATE OR REPLACE VIEW analytics.{view_name} AS "
                f"SELECT * FROM read_parquet('{path_sql}')"
            )

    def execute(self, sql: str) -> list[dict[str, Any]]:
        self.spy.submissions.append(sql)
        cur = self.con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        return [dict(zip(cols, row, strict=True)) for row in rows]

    def close(self) -> None:
        self.con.close()
