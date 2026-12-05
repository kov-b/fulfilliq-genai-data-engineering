"""Dialect-aware AST SQL policy for proposal-first NL-to-SQL."""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import sqlglot
from sqlglot import exp


class Decision(str, Enum):
    ALLOW = "allow"
    ASK_CLARIFICATION = "ask_clarification"
    REJECT = "reject"


@dataclass
class SqlPlan:
    engine: str
    dialect: str
    sql: str
    tables: list[str]
    projected_columns: list[str]
    limit: int | None
    rationale: str
    expected_metric: str | None
    estimated_risk: str
    estimated_cost: str
    fingerprint: str
    prompt_version: str = "sql_planner.v1.0.0"
    policy_version: str = "sql_policy.v1.1.0"


@dataclass
class PolicyResult:
    decision: Decision
    code: str
    message: str
    plan: SqlPlan | None = None
    engine_submission: bool = False


@dataclass
class Confirmation:
    token: str
    fingerprint: str
    policy_version: str
    expires_at: float


WRITE_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|GRANT|COPY|UNLOAD|CALL|TRUNCATE|REPLACE)\b",
    re.I,
)


# Functions that read the environment, engine settings, files, or catalogs, or that act on
# sessions, are denied anywhere in a plan, including in the projection.
DENIED_FUNCTIONS = frozenset(
    {
        "getenv",
        "current_setting",
        "set_config",
        "pg_read_file",
        "pg_sleep",
        "pg_terminate_backend",
        "pg_cancel_backend",
        "sleep",
        "read_text",
        "read_blob",
        "read_csv",
        "read_csv_auto",
        "read_parquet",
        "read_json",
        "read_json_auto",
        "read_json_objects",
        "sniff_csv",
        "glob",
        "query",
        "query_table",
        "parquet_metadata",
        "parquet_schema",
        "duckdb_secrets",
        "duckdb_settings",
        "duckdb_extensions",
        "load_extension",
    }
)

# Pasted SQL is recognised by structure, not by a leading verb alone, so questions such as
# "Create a report of line OEE" or "Select the worst lines" still reach the planner.
PASTED_SQL_PATTERNS = [
    re.compile(p, re.I | re.S)
    for p in (
        r"^select\b(?=.*\bfrom\b)",
        r"^select\s+[\d'(]",
        r"^with\s+\w+\s+as\s*\(",
        r"^insert\s+(into|or)\b",
        r"^update\s+[\w.\"]+\s+set\b",
        r"^delete\s+from\b",
        r"^(drop|truncate)\s+(table|view|schema|database|index|macro|secret|sequence|function|type)\b",
        r"^truncate\s+[\w.\"]+\s*$",
        r"^alter\s+(table|view|schema|database)\b",
        r"^create\s+(or\s+replace\s+)?(temp(orary)?\s+)?"
        r"(table|view|schema|database|index|macro|secret|sequence|function|type|role|user)\b",
        r"^(grant|revoke)\b.*\bon\b",
        r"^merge\s+into\b",
        r"^copy\s+(\(|[\w.\"]+\s+(to|from)\b)",
        r"^unload\s*\(",
        r"^call\s+[\w.]+\s*\(",
        r"^explain\s+(analyze\s+)?(select|with)\b",
        r"^(attach|detach)\s+",
        r"^(install|load)\s+[\w.]+\s*$",
        r"^pragma\s+\w+",
        r"^set\s+\w+\s*(=|to)\s*",
        r"^(export|import)\s+database\b",
        r"^(vacuum|checkpoint)\b\s*\w*\s*$",
        r"^(begin|commit|rollback)\b(\s+transaction)?\s*$",
        r"^use\s+[\w.]+\s*$",
    )
]


def looks_like_sql(text: str) -> bool:
    """True when the input is a pasted SQL statement rather than a question."""
    stripped = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    stripped = re.sub(r"--[^\n]*", "", stripped).strip().rstrip(";").strip()
    return any(pattern.search(stripped) for pattern in PASTED_SQL_PATTERNS)


def _function_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    try:
        return node.sql_name().lower()
    except Exception:  # noqa: BLE001
        return type(node).__name__.lower()


def fingerprint_sql(sql: str, policy_version: str) -> str:
    canonical = re.sub(r"\s+", " ", sql.strip()).lower()
    material = f"{policy_version}|{canonical}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class SqlPolicy:
    version = "sql_policy.v1.1.0"

    def __init__(self, config: dict[str, Any]) -> None:
        sql_cfg = config.get("sql", {})
        # A profile with a different allowlist carries its own version, so confirmations
        # issued under one policy never validate under another.
        self.version = (config.get("versions") or {}).get("sql_policy", type(self).version)
        self.allowlisted = set(sql_cfg.get("allowlisted_views", []))
        self.restricted_columns = {c.lower() for c in sql_cfg.get("restricted_columns", [])}
        self.default_limit = int(sql_cfg.get("default_limit", 100))
        self.max_joins = int(sql_cfg.get("max_joins", 3))
        self.dialect = sql_cfg.get("dialect", "duckdb")
        self.engine = sql_cfg.get("engine", "duckdb")
        self.confirmation_ttl = int(sql_cfg.get("confirmation_ttl_seconds", 300))

    def plan_from_question(self, question: str, schema_context: dict[str, Any] | None = None) -> PolicyResult:
        q = question.strip()
        q_lower = q.lower()

        # Pasted SQL always goes through the AST policy; it is never swapped for a canned plan.
        if (
            looks_like_sql(q)
            or "delete " in q_lower
            or "drop " in q_lower
            or (";" in q and q_lower.count("select") >= 1)
        ):
            maybe_sql = q
            # Prefer extracting SQL-like content
            return self.validate_sql_text(maybe_sql, rationale="user-supplied SQL candidate")

        if any(tok in q_lower for tok in ["customer email", "employee name", "api key", "password"]):
            return PolicyResult(
                decision=Decision.REJECT,
                code="RESTRICTED_COLUMN",
                message="Request references restricted/PII columns that are not available in allowlisted views.",
            )

        if "line performance" in q_lower and "oee" not in q_lower:
            return PolicyResult(
                decision=Decision.ASK_CLARIFICATION,
                code="AMBIGUOUS_METRIC",
                message=(
                    "Clarify whether 'line performance' means OEE performance factor, throughput, or defect rate."
                ),
            )

        if "late" in q_lower and ("week" in q_lower or "carrier" in q_lower or "shipment" in q_lower):
            sql = (
                "SELECT week_start, carrier, packages, late_packages, late_shipment_rate "
                "FROM analytics.v_weekly_late_shipment "
                "ORDER BY week_start DESC, carrier "
                "LIMIT 24"
            )
            return self.validate_sql_text(
                sql,
                rationale="Weekly late-shipment rate from allowlisted analytics view.",
                expected_metric="late_shipment_rate",
            )

        if "oee" in q_lower:
            sql = (
                "SELECT event_date, facility_id, line_id, availability, performance, quality, oee "
                "FROM analytics.v_line_oee_daily "
                "WHERE line_id = 'LINE-3' "
                "ORDER BY event_date DESC "
                "LIMIT 14"
            )
            return self.validate_sql_text(
                sql,
                rationale="Line OEE daily from allowlisted analytics view.",
                expected_metric="oee",
            )

        if "defect" in q_lower:
            sql = (
                "SELECT event_date, line_id, product_id, defect_rate "
                "FROM analytics.v_packaging_defect_daily "
                "ORDER BY event_date DESC "
                "LIMIT 50"
            )
            return self.validate_sql_text(
                sql,
                rationale="Packaging defect rate from allowlisted analytics view.",
                expected_metric="defect_rate",
            )

        return PolicyResult(
            decision=Decision.ASK_CLARIFICATION,
            code="UNSUPPORTED_OR_AMBIGUOUS",
            message="No allowlisted metric mapping found for this question. Please restate with a known metric.",
        )

    def validate_sql_text(
        self,
        sql: str,
        rationale: str = "",
        expected_metric: str | None = None,
    ) -> PolicyResult:
        # Reject comment evasion attempts early (policy: comments not escape hatch)
        if "--" in sql or "/*" in sql or "*/" in sql:
            # still try parse after stripping? Spec says no comments as escape hatch -> reject
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_PARSE_OR_MULTI_STATEMENT_DENIED",
                message="SQL comments are not permitted in governed plans.",
            )

        # Multi-statement via semicolon
        parts = [p.strip() for p in sql.split(";") if p.strip()]
        if len(parts) > 1:
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_MULTI_STATEMENT_DENIED",
                message="Multiple SQL statements are not allowed.",
            )

        candidate = parts[0] if parts else sql.strip()

        # EXPLAIN ANALYZE runs the statement; plain EXPLAIN SELECT is validated as its SELECT.
        if re.match(r"\s*explain\s+analyze\b", candidate, re.I):
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_WRITE_DENIED",
                message="EXPLAIN ANALYZE executes the statement and is not permitted.",
            )
        explain = re.match(r"\s*explain\s+(.*)$", candidate, re.I | re.S)
        if explain:
            inner = self.validate_sql_text(explain.group(1), rationale, expected_metric)
            if inner.decision != Decision.ALLOW or inner.plan is None:
                return inner
            inner.plan.sql = "EXPLAIN " + inner.plan.sql
            inner.plan.fingerprint = fingerprint_sql(inner.plan.sql, self.version)
            return inner

        # Keyword filters are a backstop to the AST checks; ignore words inside string literals.
        scan = re.sub(r"'(?:[^']|'')*'", "''", candidate)
        if WRITE_KEYWORDS.search(scan) and not scan.strip().lower().startswith("select"):
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_WRITE_DENIED",
                message="Write/DDL/DML statements are denied before executor submission.",
            )
        # Also catch DELETE/DROP embedded even if starting with select... no, multi already handled.
        if re.search(r"\b(DELETE|DROP|UPDATE|INSERT|ALTER|CREATE|GRANT|COPY|UNLOAD|MERGE|CALL)\b", scan, re.I):
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_WRITE_DENIED",
                message="Statement contains write/DDL keywords and is denied.",
            )

        try:
            expressions = sqlglot.parse(candidate, read=self.dialect)
        except Exception as exc:  # noqa: BLE001
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_PARSE_OR_MULTI_STATEMENT_DENIED",
                message=f"SQL could not be parsed: {exc}",
            )

        if len(expressions) != 1 or expressions[0] is None:
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_PARSE_OR_MULTI_STATEMENT_DENIED",
                message="Exactly one SQL statement is required.",
            )

        tree = expressions[0]
        explain_types = tuple(
            t for t in (getattr(exp, "Explain", None), getattr(exp, "Command", None)) if t is not None
        )
        if explain_types and isinstance(tree, explain_types) and str(tree).upper().startswith("EXPLAIN"):
            inner = getattr(tree, "this", None)
            if inner is None or not isinstance(inner, exp.Select):
                # Some dialects parse EXPLAIN as Command without nested Select
                return PolicyResult(
                    decision=Decision.REJECT,
                    code="SQL_WRITE_DENIED",
                    message="Only EXPLAIN SELECT is permitted when EXPLAIN is used.",
                )
            select_tree: exp.Expression = inner
        elif isinstance(tree, exp.Select) or (
            isinstance(tree, exp.With) and isinstance(tree.this, exp.Select)
        ):
            select_tree = tree
        else:
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_WRITE_DENIED",
                message="Only SELECT (or approved EXPLAIN SELECT) statements are allowed.",
            )

        for func in select_tree.find_all(exp.Func):
            name = _function_name(func)
            if name in DENIED_FUNCTIONS:
                return PolicyResult(
                    decision=Decision.REJECT,
                    code="SQL_FUNCTION_DENIED",
                    message=f"Function not permitted in governed plans: {name}",
                )

        # CTE names are local aliases; the tables inside each CTE body are still checked below.
        cte_names = {cte.alias_or_name.lower() for cte in select_tree.find_all(exp.CTE)}

        tables: list[str] = []
        for tbl in select_tree.find_all(exp.Table):
            # sqlglot Table.db/catalog may be str; .name is the table identifier
            parts: list[str] = []
            for part in (tbl.catalog, tbl.db):
                if not part:
                    continue
                parts.append(part if isinstance(part, str) else getattr(part, "name", str(part)))
            table_name = tbl.name or (
                tbl.this if isinstance(tbl.this, str) else getattr(tbl.this, "name", None)
            )
            if table_name:
                parts.append(str(table_name))
            name = ".".join(parts)
            if len(parts) == 1 and name.lower() in cte_names:
                continue
            tables.append(name)

        if not tables:
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_OBJECT_DENIED",
                message="No table/view referenced.",
            )

        for t in tables:
            if t not in self.allowlisted:
                return PolicyResult(
                    decision=Decision.REJECT,
                    code="SQL_OBJECT_DENIED",
                    message=f"Object not allowlisted: {t}",
                )

        # Restricted columns
        for col in select_tree.find_all(exp.Column):
            if col.name.lower() in self.restricted_columns:
                return PolicyResult(
                    decision=Decision.REJECT,
                    code="RESTRICTED_COLUMN",
                    message=f"Restricted column requested: {col.name}",
                )

        # Star / unbounded projection caution: allow only if LIMIT present and view is allowlisted;
        # still reject SELECT *
        for star in select_tree.find_all(exp.Star):
            if isinstance(star.parent, exp.Func):
                continue  # COUNT(*) aggregates rows; it does not project every column.
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_WILDCARD_DENIED",
                message="SELECT * is not permitted; project explicit columns.",
            )

        joins = list(select_tree.find_all(exp.Join))
        if len(joins) > self.max_joins:
            return PolicyResult(
                decision=Decision.REJECT,
                code="SQL_JOIN_LIMIT",
                message=f"Join count {len(joins)} exceeds max_joins={self.max_joins}",
            )

        limit_node = select_tree.args.get("limit")
        limit_val = None
        if limit_node is not None:
            try:
                limit_val = int(limit_node.expression.this)
            except Exception:  # noqa: BLE001
                limit_val = self.default_limit
        else:
            # Enforce limit by rewriting
            candidate = candidate.rstrip(";") + f" LIMIT {self.default_limit}"
            limit_val = self.default_limit

        projected: list[str] = []
        select_expr = select_tree if isinstance(select_tree, exp.Select) else select_tree.this
        if isinstance(select_expr, exp.Select):
            for projection in select_expr.expressions:
                projected.append(projection.alias_or_name)

        fp = fingerprint_sql(candidate, self.version)
        plan = SqlPlan(
            engine=self.engine,
            dialect=self.dialect,
            sql=candidate,
            tables=tables,
            projected_columns=projected,
            limit=limit_val,
            rationale=rationale or "Validated allowlisted read-only plan.",
            expected_metric=expected_metric,
            estimated_risk="low",
            estimated_cost="local_duckdb_unavailable_cloud_cost",
            fingerprint=fp,
            policy_version=self.version,
        )
        return PolicyResult(decision=Decision.ALLOW, code="SQL_ALLOW", message="Plan allowed pending confirmation.", plan=plan)

    def issue_confirmation(self, plan: SqlPlan) -> Confirmation:
        token = hashlib.sha256(f"{plan.fingerprint}:{time.time()}".encode()).hexdigest()[:24]
        return Confirmation(
            token=token,
            fingerprint=plan.fingerprint,
            policy_version=plan.policy_version,
            expires_at=time.time() + self.confirmation_ttl,
        )

    def validate_confirmation(self, plan: SqlPlan, confirmation: Confirmation) -> bool:
        # A plan confirmed under another policy version (older rules, or another profile's
        # allowlist) must be proposed and confirmed again under this one.
        if plan.policy_version != self.version:
            return False
        if confirmation.fingerprint != plan.fingerprint:
            return False
        if confirmation.policy_version != plan.policy_version:
            return False
        if time.time() > confirmation.expires_at:
            return False
        return True


@dataclass
class ReadOnlyQueryExecutor:
    sandbox: Any
    policy: SqlPolicy
    spy_submissions: list[str] = field(default_factory=list)

    def execute(self, plan: SqlPlan, confirmation: Confirmation) -> dict[str, Any]:
        if not self.policy.validate_confirmation(plan, confirmation):
            return {
                "ok": False,
                "engine_submission": False,
                "error": "confirmation_mismatch_or_expired",
            }
        # Re-validate immediately before submit
        recheck = self.policy.validate_sql_text(plan.sql, rationale=plan.rationale, expected_metric=plan.expected_metric)
        if recheck.decision != Decision.ALLOW or recheck.plan is None:
            return {
                "ok": False,
                "engine_submission": False,
                "error": recheck.code,
                "message": recheck.message,
            }
        if recheck.plan.fingerprint != plan.fingerprint:
            return {
                "ok": False,
                "engine_submission": False,
                "error": "plan_changed_after_confirmation",
            }
        rows = self.sandbox.execute(plan.sql)
        self.spy_submissions.append(plan.sql)
        return {
            "ok": True,
            "engine_submission": True,
            "rows": rows,
            "row_count": len(rows),
            "fingerprint": plan.fingerprint,
        }
