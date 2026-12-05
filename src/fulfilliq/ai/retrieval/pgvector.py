"""Read-only pgvector SELECT builder.

This is an optional local/SQL shape for the same citation metadata the
OpenSearch adapter returns. It is not executed here, and the governed
analytics policy still has to allow the target before any engine sees it.
"""

from __future__ import annotations

import re

_TABLE = re.compile(r"analytics\.[a-z][a-z0-9_]{0,62}")
_SCOPE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def build_pgvector_select(
    *,
    table: str,
    vector: list[float],
    k: int,
    facility_scope: str,
) -> str:
    if not _TABLE.fullmatch(table):
        raise ValueError("table_not_allowlisted")
    if not _SCOPE.fullmatch(facility_scope):
        raise ValueError("scope_invalid")
    if k < 1 or k > 50:
        raise ValueError("k_out_of_range")
    literal = "[" + ",".join(f"{float(value):.6f}" for value in vector) + "]"
    return (
        "SELECT chunk_id, document_id, left(content, 500) AS content "
        f"FROM {table} "
        f"WHERE facility_scope IN ('{facility_scope}', 'all') "
        f"ORDER BY embedding <=> '{literal}' "
        f"LIMIT {int(k)}"
    )
