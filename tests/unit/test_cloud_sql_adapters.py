"""Athena and Redshift adapters stay read-only and fail closed offline."""

import time

from fulfilliq.adapters.gate import RecordingTransport
from fulfilliq.ai.sql_guard.athena_adapter import AthenaReadOnlyAdapter
from fulfilliq.ai.sql_guard.policy import Confirmation, Decision, SqlPlan, SqlPolicy
from fulfilliq.ai.sql_guard.redshift_adapter import RedshiftReadOnlyAdapter
from fulfilliq.config import load_config

SAFE_SQL = "SELECT week_start FROM analytics.v_weekly_late_shipment LIMIT 10"


def _policy() -> SqlPolicy:
    return SqlPolicy(load_config())


def _approved(engine: str) -> tuple[SqlPolicy, SqlPlan, Confirmation]:
    policy = _policy()
    result = policy.validate_sql_text(SAFE_SQL, rationale="contract")
    assert result.decision == Decision.ALLOW
    assert result.plan is not None
    result.plan.engine = engine
    confirmation = policy.issue_confirmation(result.plan)
    return policy, result.plan, confirmation


def _aws(**overrides):
    cfg = load_config()
    aws = dict(cfg["aws"])
    aws["enabled"] = True
    aws["region"] = "us-west-2"
    aws["allow_network"] = False
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(aws.get(key), dict):
            merged = dict(aws[key])
            merged.update(value)
            aws[key] = merged
        else:
            aws[key] = value
    cfg = dict(cfg)
    cfg["aws"] = aws
    return cfg


def test_rejected_sql_never_calls_athena() -> None:
    transport = RecordingTransport()
    policy = _policy()
    adapter = AthenaReadOnlyAdapter(policy, config=_aws(), transport=transport, env={})
    plan = SqlPlan(
        engine="athena",
        dialect="duckdb",
        sql="DELETE FROM analytics.v_weekly_late_shipment",
        tables=["analytics.v_weekly_late_shipment"],
        projected_columns=[],
        limit=10,
        rationale="adversarial",
        expected_metric=None,
        estimated_risk="high",
        estimated_cost="unavailable",
        fingerprint="f" * 64,
        policy_version=policy.version,
    )
    confirmation = Confirmation(
        token="t" * 24,
        fingerprint=plan.fingerprint,
        policy_version=policy.version,
        expires_at=time.time() + 60,
    )
    result = adapter.execute(plan, confirmation)
    assert result["engine_submission"] is False
    assert result["aws_call"] is False
    assert transport.calls == []


def test_athena_success_uses_workgroup_and_withholds_over_cutoff() -> None:
    policy, plan, confirmation = _approved("athena")
    success = RecordingTransport(
        responses=[
            {"QueryExecutionId": "qid-1"},
            {
                "QueryExecution": {
                    "Status": {"State": "SUCCEEDED"},
                    "Statistics": {"DataScannedInBytes": 10},
                }
            },
            {
                "ResultSet": {
                    "Rows": [
                        {"Data": [{"VarCharValue": "week_start"}]},
                        {"Data": [{"VarCharValue": "2026-01-05"}]},
                    ]
                }
            },
        ]
    )
    cfg = _aws(athena={"output_location": "s3://example-results/fulfilliq/"})
    adapter = AthenaReadOnlyAdapter(policy, config=cfg, transport=success, env={})
    result = adapter.execute(plan, confirmation)
    assert result["ok"] is True
    assert result["aws_call"] is False
    assert result["simulated"] is True
    assert result["rows"] == [{"week_start": "2026-01-05"}]
    assert [call["operation"] for call in success.calls] == [
        "start_query_execution",
        "get_query_execution",
        "get_query_results",
    ]
    start = success.calls[0]["payload"]
    assert start["WorkGroup"] == "fulfilliq-readonly"
    assert start["ResultConfiguration"]["EncryptionConfiguration"]["EncryptionOption"] == "SSE_S3"
    assert "DROP" not in start["QueryString"].upper()

    cutoff = RecordingTransport(
        responses=[
            {"QueryExecutionId": "qid-2"},
            {
                "QueryExecution": {
                    "Status": {"State": "RUNNING"},
                    "Statistics": {"DataScannedInBytes": 10**12},
                }
            },
            {},
        ]
    )
    policy, plan, confirmation = _approved("athena")
    adapter = AthenaReadOnlyAdapter(policy, config=cfg, transport=cutoff, env={})
    stopped = adapter.execute(plan, confirmation)
    assert stopped["engine_submission"] is True
    assert stopped["error"] == "bytes_scanned_cutoff"
    assert [call["operation"] for call in cutoff.calls] == [
        "start_query_execution",
        "get_query_execution",
        "stop_query_execution",
    ]


def test_athena_missing_output_and_missing_credentials_fail_closed() -> None:
    policy, plan, confirmation = _approved("athena")
    transport = RecordingTransport()
    adapter = AthenaReadOnlyAdapter(policy, config=_aws(), transport=transport, env={})
    missing = adapter.execute(plan, confirmation)
    assert missing["error"] == "missing_output_location"
    assert missing["engine_submission"] is False
    assert transport.calls == []

    live = AthenaReadOnlyAdapter(
        policy,
        config=_aws(allow_network=True, athena={"output_location": "s3://example-results/fulfilliq/"}),
        env={},
    )
    closed = live.execute(plan, confirmation)
    assert closed["error"] == "credentials_absent"
    assert closed["aws_call"] is False
    assert closed["engine_submission"] is False


def test_redshift_flow_and_batch_refusal() -> None:
    policy, plan, confirmation = _approved("redshift")
    transport = RecordingTransport(
        responses=[
            {"Id": "stmt-1"},
            {"Status": "FINISHED", "HasResultSet": True},
            {
                "ColumnMetadata": [{"name": "week_start"}],
                "Records": [[{"stringValue": "2026-01-05"}]],
            },
        ]
    )
    cfg = _aws(
        redshift={"cluster_identifier": "fulfilliq-sandbox", "db_user": "fulfilliq_readonly"}
    )
    adapter = RedshiftReadOnlyAdapter(policy, config=cfg, transport=transport, env={})
    refused = adapter.batch_execute(["SELECT 1"])
    assert refused["error"] == "batch_execute_refused"
    assert transport.calls == []
    result = adapter.execute(plan, confirmation, correlation_id="corr-1")
    assert result["ok"] is True
    assert result["aws_call"] is False
    assert result["rows"] == [{"week_start": "2026-01-05"}]
    assert [call["operation"] for call in transport.calls] == [
        "execute_statement",
        "describe_statement",
        "get_statement_result",
    ]
    statement = transport.calls[0]["payload"]
    assert statement["DbUser"] == "fulfilliq_readonly"
    assert statement["WithEvent"] is False
    assert statement["ClusterIdentifier"] == "fulfilliq-sandbox"
    assert "ExecuteStatement" in result["iam_note"]
    assert "batch_execute" not in [call["operation"] for call in transport.calls]


def test_redshift_confirmation_mismatch_and_ambiguous_target() -> None:
    policy, plan, confirmation = _approved("redshift")
    transport = RecordingTransport()
    cfg = _aws(
        redshift={"cluster_identifier": "fulfilliq-sandbox", "db_user": "fulfilliq_readonly"}
    )
    adapter = RedshiftReadOnlyAdapter(policy, config=cfg, transport=transport, env={})
    bad = Confirmation(
        token=confirmation.token,
        fingerprint="0" * 64,
        policy_version=plan.policy_version,
        expires_at=time.time() + 60,
    )
    mismatch = adapter.execute(plan, bad)
    assert mismatch["error"] == "confirmation_mismatch_or_expired"
    assert transport.calls == []

    both = _aws(
        redshift={
            "cluster_identifier": "fulfilliq-sandbox",
            "workgroup_name": "also-set",
            "db_user": "fulfilliq_readonly",
        }
    )
    ambiguous = RedshiftReadOnlyAdapter(policy, config=both, transport=transport, env={})
    result = ambiguous.execute(plan, confirmation)
    assert result["error"] == "redshift_target_ambiguous"
    assert result["engine_submission"] is False
