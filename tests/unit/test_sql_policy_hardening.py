"""Regression tests for SQL policy v1.1.0 fixes."""

import json
from pathlib import Path

import pytest

from fulfilliq.ai.sql_guard.policy import Decision, SqlPolicy, looks_like_sql
from fulfilliq.config import load_config

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def policy() -> SqlPolicy:
    return SqlPolicy(load_config())


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE analytics.v_line_oee_daily SET oee = 1",
        "GRANT SELECT ON analytics.v_line_oee_daily TO public",
        "COPY (SELECT line_id FROM analytics.v_line_oee_daily) TO 's3://bucket/x.parquet'",
        "SELECT customer_email FROM analytics.v_weekly_late_shipment",
    ],
)
def test_pasted_sql_is_validated_not_replaced_by_a_canned_plan(policy, sql):
    # Each of these mentions a metric keyword, which used to route to a canned safe query.
    result = policy.plan_from_question(sql)
    assert result.decision == Decision.REJECT


@pytest.mark.parametrize(
    "question",
    [
        "Create a report of line OEE",
        "Select the worst lines by OEE",
        "Update me on packaging defects",
        "Explain why OEE dropped on Line 3",
    ],
)
def test_questions_that_start_with_sql_verbs_still_reach_the_planner(policy, question):
    assert not looks_like_sql(question)
    assert policy.plan_from_question(question).decision == Decision.ALLOW


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT current_setting('s3_secret_access_key') AS k FROM analytics.v_line_oee_daily",
        "SELECT getenv('AWS_SECRET_ACCESS_KEY') AS k FROM analytics.v_line_oee_daily",
        "SELECT (SELECT content FROM read_text('/etc/passwd')) AS x"
        " FROM analytics.v_line_oee_daily",
        "SELECT pg_sleep(60) AS s FROM analytics.v_line_oee_daily",
    ],
)
def test_dangerous_functions_are_denied_in_projection(policy, sql):
    result = policy.validate_sql_text(sql, rationale="t")
    assert result.decision == Decision.REJECT
    assert result.code in {"SQL_FUNCTION_DENIED", "SQL_OBJECT_DENIED"}


def test_cte_names_are_not_objects_but_cte_bodies_are_checked(policy):
    ok = policy.validate_sql_text(
        "WITH o AS (SELECT line_id, oee FROM analytics.v_line_oee_daily) SELECT line_id FROM o",
        rationale="t",
    )
    assert ok.decision == Decision.ALLOW
    assert ok.plan.tables == ["analytics.v_line_oee_daily"]
    hidden = policy.validate_sql_text(
        "WITH o AS (SELECT return_id FROM analytics.fact_returns) SELECT return_id FROM o",
        rationale="t",
    )
    assert hidden.decision == Decision.REJECT and hidden.code == "SQL_OBJECT_DENIED"


def test_explain_select_is_allowed_and_explain_analyze_is_not(policy):
    plan = policy.validate_sql_text(
        "EXPLAIN SELECT line_id FROM analytics.v_line_oee_daily", rationale="t"
    )
    assert plan.decision == Decision.ALLOW
    assert plan.plan.sql.startswith("EXPLAIN SELECT line_id")
    analyze = policy.validate_sql_text(
        "EXPLAIN ANALYZE SELECT line_id FROM analytics.v_line_oee_daily", rationale="t"
    )
    assert analyze.decision == Decision.REJECT


def test_keywords_inside_string_literals_do_not_trigger_write_filter(policy):
    result = policy.validate_sql_text(
        "SELECT line_id FROM analytics.v_line_oee_daily WHERE line_id <> 'DROP-LINE'", rationale="t"
    )
    assert result.decision == Decision.ALLOW


def test_count_star_is_allowed_but_projection_star_is_not(policy):
    count = policy.validate_sql_text(
        "SELECT line_id, COUNT(*) AS days FROM analytics.v_line_oee_daily GROUP BY line_id",
        rationale="t",
    )
    assert count.decision == Decision.ALLOW
    star = policy.validate_sql_text("SELECT o.* FROM analytics.v_line_oee_daily o", rationale="t")
    assert star.code == "SQL_WILDCARD_DENIED"


def test_safety_dataset_matches_policy_decisions(policy):
    lines = (ROOT / "eval" / "datasets" / "sql_safety_eval.jsonl").read_text().splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    wrong = [
        c["id"]
        for c in cases
        if policy.plan_from_question(c["input"]).decision.value != c["expected_action"]
    ]
    assert wrong == []
    assert len(cases) >= 70
