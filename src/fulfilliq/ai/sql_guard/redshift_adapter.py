"""Read-only Amazon Redshift Data API adapter.

Uses `execute_statement`, `describe_statement`, and `get_statement_result`
for one SELECT. `batch_execute_statement` is refused. On a provisioned
cluster the statement runs as `db_user` with temporary credentials. On a
Redshift Serverless workgroup the Data API derives the database user from the
caller's IAM identity (for a role, `IAMR:<role-name>`), so `DbUser` is not sent
and that identity is what needs USAGE/SELECT. IAM classifies
`redshift-data:ExecuteStatement` as Write even for a logical SELECT, so
this adapter still requires a database principal limited to USAGE/SELECT.
It does not grant that principal.
"""

from __future__ import annotations

from typing import Any

from fulfilliq.adapters.boto3_transport import Boto3Transport
from fulfilliq.adapters.gate import AdapterClosedError, decide_gate
from fulfilliq.ai.sql_guard.cloud_common import reject_unless_approved
from fulfilliq.ai.sql_guard.policy import Confirmation, SqlPlan, SqlPolicy

_RUNNING = {"PICKED", "STARTED", "SUBMITTED"}
_FAILED = {"ABORTED", "FAILED", "ALL"}


class RedshiftReadOnlyAdapter:
    engine = "redshift"

    def __init__(
        self,
        policy: SqlPolicy,
        *,
        config: dict[str, Any] | None = None,
        transport: Any | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        aws = (config or {}).get("aws") or {}
        redshift = aws.get("redshift") or {}
        self.policy = policy
        self.region = aws.get("region")
        self.enabled = bool(aws.get("enabled", False))
        self.allow_network = bool(aws.get("allow_network", False))
        self.cluster_identifier = redshift.get("cluster_identifier")
        self.workgroup_name = redshift.get("workgroup_name")
        self.database = redshift.get("database") or "analytics"
        self.db_user = redshift.get("db_user")
        self.max_polls = int(redshift.get("max_polls", 5))
        self.transport = transport
        self.env = env

    def batch_execute(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {
            "ok": False,
            "engine_submission": False,
            "aws_call": False,
            "error": "batch_execute_refused",
        }

    def _invoke(self, operation: str, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        gate = decide_gate(
            enabled=self.enabled,
            allow_network=self.allow_network,
            region=self.region,
            env=self.env,
            transport_injected=self.transport is not None,
        )
        if not gate.ready:
            raise AdapterClosedError(gate.reason)
        if self.transport is not None:
            return self.transport.invoke("redshift-data", operation, payload), False
        if not gate.live or not gate.region:
            raise AdapterClosedError(gate.reason)
        raw = Boto3Transport(gate.region).invoke("redshift-data", operation, payload)
        return raw, True

    def execute(
        self,
        plan: SqlPlan,
        confirmation: Confirmation,
        *,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        denied = reject_unless_approved(self.policy, plan, confirmation, engine=self.engine)
        if denied:
            return denied
        if self.cluster_identifier and not self.db_user:
            return {
                "ok": False,
                "engine_submission": False,
                "aws_call": False,
                "error": "missing_db_user",
            }
        if bool(self.cluster_identifier) == bool(self.workgroup_name):
            if self.cluster_identifier:
                reason = "redshift_target_ambiguous"
            else:
                reason = "redshift_target_missing"
            return {"ok": False, "engine_submission": False, "aws_call": False, "error": reason}

        payload: dict[str, Any] = {
            "Sql": plan.sql,
            "Database": self.database,
            "WithEvent": False,
        }
        if self.cluster_identifier:
            payload["ClusterIdentifier"] = self.cluster_identifier
            payload["DbUser"] = self.db_user
        else:
            payload["WorkgroupName"] = self.workgroup_name
        if correlation_id:
            payload["StatementName"] = correlation_id[:60]

        try:
            started, aws_call = self._invoke("execute_statement", payload)
        except AdapterClosedError as exc:
            return {"ok": False, "engine_submission": False, "aws_call": False, "error": exc.reason}

        statement_id = started.get("Id")
        if not statement_id:
            return {
                "ok": False,
                "engine_submission": True,
                "aws_call": aws_call,
                "error": "missing_statement_id",
            }

        status = "UNKNOWN"
        described: dict[str, Any] = {}
        for _ in range(self.max_polls):
            described, aws_call = self._invoke("describe_statement", {"Id": statement_id})
            status = str(described.get("Status") or "UNKNOWN")
            if status == "FINISHED":
                break
            if status in _FAILED:
                return {
                    "ok": False,
                    "engine_submission": True,
                    "aws_call": aws_call,
                    "error": "redshift_statement_failed",
                    "status": status,
                    "statement_id": statement_id,
                    "iam_note": _iam_note(),
                }
            if status not in _RUNNING:
                return {
                    "ok": False,
                    "engine_submission": True,
                    "aws_call": aws_call,
                    "error": "redshift_unexpected_status",
                    "status": status,
                    "statement_id": statement_id,
                }
        else:
            return {
                "ok": False,
                "engine_submission": True,
                "aws_call": aws_call,
                "error": "redshift_poll_timeout",
                "statement_id": statement_id,
            }

        if not described.get("HasResultSet", True):
            rows: list[dict[str, Any]] = []
        else:
            page, aws_call = self._invoke("get_statement_result", {"Id": statement_id})
            rows = _parse_redshift_rows(page)
        return {
            "ok": True,
            "engine_submission": True,
            "aws_call": aws_call,
            "simulated": self.transport is not None,
            "rows": rows,
            "row_count": len(rows),
            "fingerprint": plan.fingerprint,
            "statement_id": statement_id,
            "db_user": self.db_user if self.cluster_identifier else "derived_from_iam_identity",
            "iam_note": _iam_note(),
            "database_privileges_required": ["USAGE", "SELECT"],
        }


def _iam_note() -> str:
    return (
        "redshift-data:ExecuteStatement is an IAM Write action even for SELECT. "
        "Application policy and a USAGE/SELECT database principal are both required. "
        "This adapter does not grant either."
    )


def _field_value(field: dict[str, Any]) -> Any:
    for key in ("stringValue", "longValue", "doubleValue", "booleanValue"):
        if key in field:
            return field[key]
    if field.get("isNull"):
        return None
    return None


def _parse_redshift_rows(page: dict[str, Any]) -> list[dict[str, Any]]:
    columns = [
        col.get("name") or f"col_{i}" for i, col in enumerate(page.get("ColumnMetadata") or [])
    ]
    rows: list[dict[str, Any]] = []
    for record in page.get("Records") or []:
        values = [_field_value(field) for field in record]
        if columns:
            rows.append(dict(zip(columns, values, strict=False)))
        else:
            rows.append({f"col_{i}": value for i, value in enumerate(values)})
    return rows
