"""Read-only Amazon Athena adapter (`StartQueryExecution` flow).

The adapter pins a workgroup, refuses writes, and can cancel a running
query that crosses the scanned-bytes cutoff. It never grants IAM or
database privileges. Default configuration does not call AWS.
"""

from __future__ import annotations

from typing import Any

from fulfilliq.adapters.boto3_transport import Boto3Transport
from fulfilliq.adapters.gate import AdapterClosedError, decide_gate
from fulfilliq.ai.sql_guard.cloud_common import reject_unless_approved
from fulfilliq.ai.sql_guard.policy import Confirmation, SqlPlan, SqlPolicy


class AthenaReadOnlyAdapter:
    engine = "athena"

    def __init__(
        self,
        policy: SqlPolicy,
        *,
        config: dict[str, Any] | None = None,
        transport: Any | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        aws = (config or {}).get("aws") or {}
        athena = aws.get("athena") or {}
        self.policy = policy
        self.region = aws.get("region")
        self.enabled = bool(aws.get("enabled", False))
        self.allow_network = bool(aws.get("allow_network", False))
        self.workgroup = athena.get("workgroup") or "fulfilliq-readonly"
        self.catalog = athena.get("catalog") or "AwsDataCatalog"
        self.database = athena.get("database") or "analytics"
        self.output_location = athena.get("output_location")
        self.workgroup_enforces_output = bool(athena.get("workgroup_enforces_output", False))
        self.encryption = athena.get("encryption") or "SSE_S3"
        self.bytes_scanned_cutoff = int(athena.get("bytes_scanned_cutoff", 100_000_000))
        self.max_polls = int(athena.get("max_polls", 5))
        self.transport = transport
        self.env = env

    def _gate(self):
        return decide_gate(
            enabled=self.enabled,
            allow_network=self.allow_network,
            region=self.region,
            env=self.env,
            transport_injected=self.transport is not None,
        )

    def _invoke(self, operation: str, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        gate = self._gate()
        if not gate.ready:
            raise AdapterClosedError(gate.reason)
        if self.transport is not None:
            return self.transport.invoke("athena", operation, payload), False
        if not gate.live or not gate.region:
            raise AdapterClosedError(gate.reason)
        try:
            raw = Boto3Transport(gate.region).invoke("athena", operation, payload)
        except AdapterClosedError:
            raise
        return raw, True

    def _result_configuration(self) -> dict[str, Any] | None:
        if not self.output_location:
            return None
        return {
            "OutputLocation": self.output_location,
            "EncryptionConfiguration": {"EncryptionOption": self.encryption},
        }

    def execute(self, plan: SqlPlan, confirmation: Confirmation) -> dict[str, Any]:
        denied = reject_unless_approved(self.policy, plan, confirmation, engine=self.engine)
        if denied:
            return denied
        if not self.workgroup:
            return {
                "ok": False,
                "engine_submission": False,
                "aws_call": False,
                "error": "missing_workgroup",
            }
        result_config = self._result_configuration()
        if result_config is None and not self.workgroup_enforces_output:
            return {
                "ok": False,
                "engine_submission": False,
                "aws_call": False,
                "error": "missing_output_location",
            }
        if self.encryption == "SSE_KMS":
            return {
                "ok": False,
                "engine_submission": False,
                "aws_call": False,
                "error": "kms_key_not_configured",
            }

        payload: dict[str, Any] = {
            "QueryString": plan.sql,
            "QueryExecutionContext": {"Catalog": self.catalog, "Database": self.database},
            "WorkGroup": self.workgroup,
            "ResultReuseConfiguration": {"ResultReuseByAgeConfiguration": {"Enabled": False}},
        }
        if result_config is not None:
            payload["ResultConfiguration"] = result_config

        try:
            started, aws_call = self._invoke("start_query_execution", payload)
        except AdapterClosedError as exc:
            return {
                "ok": False,
                "engine_submission": False,
                "aws_call": False,
                "error": exc.reason,
            }

        query_id = started.get("QueryExecutionId")
        if not query_id:
            return {
                "ok": False,
                "engine_submission": True,
                "aws_call": aws_call,
                "error": "missing_query_execution_id",
            }

        state = "UNKNOWN"
        scanned = 0
        for _ in range(self.max_polls):
            try:
                described, aws_call = self._invoke(
                    "get_query_execution", {"QueryExecutionId": query_id}
                )
            except AdapterClosedError as exc:
                return {
                    "ok": False,
                    "engine_submission": True,
                    "aws_call": aws_call,
                    "error": exc.reason,
                    "query_execution_id": query_id,
                }
            execution = described.get("QueryExecution") or {}
            state = str((execution.get("Status") or {}).get("State") or "UNKNOWN")
            scanned = int((execution.get("Statistics") or {}).get("DataScannedInBytes") or 0)
            if scanned > self.bytes_scanned_cutoff and state in {"QUEUED", "RUNNING"}:
                self._invoke("stop_query_execution", {"QueryExecutionId": query_id})
                return {
                    "ok": False,
                    "engine_submission": True,
                    "aws_call": aws_call,
                    "error": "bytes_scanned_cutoff",
                    "query_execution_id": query_id,
                    "data_scanned_bytes": scanned,
                }
            if state == "SUCCEEDED" and scanned > self.bytes_scanned_cutoff:
                return {
                    "ok": False,
                    "engine_submission": True,
                    "aws_call": aws_call,
                    "error": "bytes_scanned_cutoff",
                    "query_execution_id": query_id,
                    "data_scanned_bytes": scanned,
                }
            if state == "SUCCEEDED":
                break
            if state in {"FAILED", "CANCELLED"}:
                return {
                    "ok": False,
                    "engine_submission": True,
                    "aws_call": aws_call,
                    "error": "athena_query_failed",
                    "state": state,
                    "query_execution_id": query_id,
                }
            if state not in {"QUEUED", "RUNNING"}:
                return {
                    "ok": False,
                    "engine_submission": True,
                    "aws_call": aws_call,
                    "error": "athena_query_unexpected_state",
                    "state": state,
                    "query_execution_id": query_id,
                }
        else:
            return {
                "ok": False,
                "engine_submission": True,
                "aws_call": aws_call,
                "error": "athena_poll_timeout",
                "query_execution_id": query_id,
            }

        try:
            results, aws_call = self._invoke(
                "get_query_results",
                {"QueryExecutionId": query_id, "MaxResults": max(plan.limit or 100, 1)},
            )
        except AdapterClosedError as exc:
            return {
                "ok": False,
                "engine_submission": True,
                "aws_call": aws_call,
                "error": exc.reason,
                "query_execution_id": query_id,
            }
        rows = _parse_athena_rows(results)
        return {
            "ok": True,
            "engine_submission": True,
            "aws_call": aws_call,
            "simulated": self.transport is not None,
            "rows": rows,
            "row_count": len(rows),
            "fingerprint": plan.fingerprint,
            "query_execution_id": query_id,
            "workgroup": self.workgroup,
            "data_scanned_bytes": scanned,
            "database_privileges_required": ["USAGE", "SELECT"],
        }


def _parse_athena_rows(results: dict[str, Any]) -> list[dict[str, Any]]:
    raw_rows = ((results.get("ResultSet") or {}).get("Rows")) or []
    if not raw_rows:
        return []
    header = [_cell(cell) for cell in raw_rows[0].get("Data") or []]
    parsed: list[dict[str, Any]] = []
    for raw in raw_rows[1:]:
        values = [_cell(cell) for cell in raw.get("Data") or []]
        parsed.append(dict(zip(header, values, strict=False)))
    return parsed


def _cell(cell: dict[str, Any]) -> str:
    if "VarCharValue" in cell:
        return str(cell["VarCharValue"])
    return ""
