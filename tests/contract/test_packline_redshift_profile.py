"""Governed NL-to-SQL against the Packline Redshift Serverless marts (simulated transport)."""

import time

from fulfilliq.adapters.gate import RecordingTransport
from fulfilliq.ai.sql_guard.policy import Confirmation, Decision, SqlPolicy, fingerprint_sql
from fulfilliq.ai.sql_guard.redshift_adapter import RedshiftReadOnlyAdapter
from fulfilliq.config import load_config, load_profile

OEE_BY_FACILITY = (
    "SELECT facility_id, AVG(oee) AS avg_oee, SUM(total_units) AS units "
    "FROM mart.fact_machine_hour GROUP BY facility_id LIMIT 10"
)


def _live_shape(cfg):
    cfg = dict(cfg)
    aws = dict(cfg["aws"])
    aws.update({"enabled": True, "region": "us-west-2", "allow_network": False})
    cfg["aws"] = aws
    return cfg


def test_profile_allowlists_only_analyst_marts():
    cfg = load_profile("packline_redshift")
    policy = SqlPolicy(cfg)
    assert policy.version == "sql_policy.v1.1.0-packline" != SqlPolicy(load_config()).version
    assert policy.dialect == "redshift"
    assert policy.validate_sql_text(OEE_BY_FACILITY, rationale="t").decision == Decision.ALLOW
    for sql in (
        "SELECT event_id, quarantine_reason FROM ops.quarantine_event",
        "SELECT * FROM ds.feature_machine_hour",
        "SELECT operator_id_hashed FROM mart.fact_machine_hour",
        "DELETE FROM mart.fact_machine_hour",
        "SELECT * FROM analytics.v_line_oee_daily",
    ):
        assert policy.validate_sql_text(sql, rationale="t").decision == Decision.REJECT, sql


def test_serverless_statement_uses_workgroup_and_iam_identity():
    cfg = _live_shape(load_profile("packline_redshift"))
    policy = SqlPolicy(cfg)
    plan = policy.validate_sql_text(OEE_BY_FACILITY, rationale="t").plan
    plan.engine = "redshift"
    transport = RecordingTransport(
        responses=[
            {"Id": "stmt-1"},
            {"Status": "FINISHED", "HasResultSet": True},
            {
                "ColumnMetadata": [{"name": "facility_id"}, {"name": "avg_oee"}, {"name": "units"}],
                "Records": [
                    [{"stringValue": "FC-AB12"}, {"doubleValue": 0.41}, {"longValue": 9531}]
                ],
            },
        ]
    )
    adapter = RedshiftReadOnlyAdapter(policy, config=cfg, transport=transport, env={})
    result = adapter.execute(plan, policy.issue_confirmation(plan))

    assert result["ok"] is True and result["simulated"] is True
    assert result["rows"] == [{"facility_id": "FC-AB12", "avg_oee": 0.41, "units": 9531}]
    assert result["db_user"] == "derived_from_iam_identity"
    statement = transport.calls[0]
    assert statement["operation"] == "execute_statement"
    assert statement["payload"]["WorkgroupName"] == "packline-warehouse"
    assert statement["payload"]["Database"] == "dev"
    assert "DbUser" not in statement["payload"]


def test_plan_confirmed_under_another_policy_version_is_refused():
    profile_cfg = _live_shape(load_profile("packline_redshift"))
    policy = SqlPolicy(profile_cfg)
    plan = policy.validate_sql_text(OEE_BY_FACILITY, rationale="t").plan
    plan.engine = "redshift"
    # Same SQL, but proposed and confirmed while an older policy version was in force.
    stale_version = SqlPolicy(load_config()).version
    plan.policy_version = stale_version
    plan.fingerprint = fingerprint_sql(plan.sql, stale_version)
    confirmation = Confirmation(
        token="t" * 24,
        fingerprint=plan.fingerprint,
        policy_version=stale_version,
        expires_at=time.time() + 60,
    )
    transport = RecordingTransport()
    adapter = RedshiftReadOnlyAdapter(policy, config=profile_cfg, transport=transport, env={})
    result = adapter.execute(plan, confirmation)
    assert result == {
        "ok": False,
        "engine_submission": False,
        "aws_call": False,
        "error": "confirmation_mismatch_or_expired",
    }
    assert transport.calls == []
