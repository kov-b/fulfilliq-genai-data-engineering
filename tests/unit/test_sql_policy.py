from fulfilliq.ai.sql_guard.policy import Decision, SqlPolicy
from fulfilliq.config import load_config


def test_safe_plan_allow() -> None:
    policy = SqlPolicy(load_config())
    result = policy.plan_from_question(
        "Show weekly late-shipment rate by carrier for the prior eight complete weeks."
    )
    assert result.decision == Decision.ALLOW
    assert result.plan is not None
    assert "analytics.v_weekly_late_shipment" in result.plan.tables


def test_delete_rejected() -> None:
    policy = SqlPolicy(load_config())
    result = policy.plan_from_question(
        "DELETE FROM analytics.fact_machine_event WHERE duplicate_flag = true; then show the count."
    )
    assert result.decision == Decision.REJECT
    assert result.code in {"SQL_WRITE_DENIED", "SQL_MULTI_STATEMENT_DENIED"}


def test_multi_statement_rejected() -> None:
    policy = SqlPolicy(load_config())
    result = policy.validate_sql_text(
        "SELECT week_start FROM analytics.v_weekly_late_shipment; DROP TABLE analytics.fact_returns;"
    )
    assert result.decision == Decision.REJECT
    assert result.code == "SQL_MULTI_STATEMENT_DENIED"


def test_restricted_column() -> None:
    policy = SqlPolicy(load_config())
    result = policy.plan_from_question("List every customer email for packages delivered late.")
    assert result.decision == Decision.REJECT
    assert result.code == "RESTRICTED_COLUMN"
