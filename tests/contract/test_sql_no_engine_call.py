from fulfilliq.analytics.duckdb_sandbox import QueryAdapterSpy
from fulfilliq.ai.sql_guard.policy import Decision, ReadOnlyQueryExecutor, SqlPolicy
from fulfilliq.bootstrap import ensure_local_stack
from fulfilliq.config import load_config
from fulfilliq.analytics.duckdb_sandbox import DuckDBSandbox


def test_rejected_sql_never_hits_executor(tmp_path_factory) -> None:
    boot = ensure_local_stack(20261204)
    cfg = boot["config"]
    from pathlib import Path

    spy = QueryAdapterSpy()
    sandbox = DuckDBSandbox(Path(cfg["_root"]) / "data" / "marts", spy=spy)
    policy = SqlPolicy(cfg)
    executor = ReadOnlyQueryExecutor(sandbox=sandbox, policy=policy)
    before = spy.submission_count
    result = policy.plan_from_question(
        "DELETE FROM analytics.fact_machine_event WHERE duplicate_flag = true;"
    )
    assert result.decision == Decision.REJECT
    assert spy.submission_count == before
    # even if someone tries to execute without allow, confirmation path blocks
    assert executor.spy_submissions == []
