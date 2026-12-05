"""Governed NL-to-SQL service facade."""

from __future__ import annotations

from typing import Any

from fulfilliq.ai.sql_guard.policy import Confirmation, Decision, ReadOnlyQueryExecutor, SqlPolicy


class GovernedSqlService:
    def __init__(self, policy: SqlPolicy, executor: ReadOnlyQueryExecutor | None = None) -> None:
        self.policy = policy
        self.executor = executor
        self._pending: dict[str, Confirmation] = {}

    def propose(self, question: str) -> dict[str, Any]:
        result = self.policy.plan_from_question(question)
        payload: dict[str, Any] = {
            "decision": result.decision.value,
            "code": result.code,
            "message": result.message,
            "engine_submission": False,
        }
        if result.plan:
            conf = self.policy.issue_confirmation(result.plan)
            self._pending[result.plan.fingerprint] = conf
            payload["plan"] = {
                "sql": result.plan.sql,
                "tables": result.plan.tables,
                "projected_columns": result.plan.projected_columns,
                "limit": result.plan.limit,
                "rationale": result.plan.rationale,
                "fingerprint": result.plan.fingerprint,
                "policy_version": result.plan.policy_version,
                "estimated_cost": result.plan.estimated_cost,
            }
            payload["confirmation_token"] = conf.token
        return payload

    def confirm_and_execute(self, fingerprint: str, confirmation_token: str) -> dict[str, Any]:
        if self.executor is None:
            return {"ok": False, "engine_submission": False, "error": "executor_unavailable"}
        conf = self._pending.get(fingerprint)
        if conf is None or conf.token != confirmation_token:
            return {"ok": False, "engine_submission": False, "error": "unknown_or_mismatched_confirmation"}
        # Rebuild plan by trusting stored fingerprint via propose path is awkward;
        # require caller to pass sql through validate again using stored confirmation only if plan known.
        return {
            "ok": False,
            "engine_submission": False,
            "error": "use_execute_plan",
            "message": "Call execute_plan with the displayed plan and confirmation token.",
        }

    def execute_plan(self, plan_dict: dict[str, Any], confirmation_token: str) -> dict[str, Any]:
        if self.executor is None:
            return {"ok": False, "engine_submission": False, "error": "executor_unavailable"}
        from fulfilliq.ai.sql_guard.policy import SqlPlan

        plan = SqlPlan(
            engine=plan_dict.get("engine", self.policy.engine),
            dialect=plan_dict.get("dialect", self.policy.dialect),
            sql=plan_dict["sql"],
            tables=plan_dict["tables"],
            projected_columns=plan_dict.get("projected_columns", []),
            limit=plan_dict.get("limit"),
            rationale=plan_dict.get("rationale", ""),
            expected_metric=plan_dict.get("expected_metric"),
            estimated_risk=plan_dict.get("estimated_risk", "low"),
            estimated_cost=plan_dict.get("estimated_cost", "unavailable"),
            fingerprint=plan_dict["fingerprint"],
            policy_version=plan_dict.get("policy_version", self.policy.version),
        )
        conf = self._pending.get(plan.fingerprint)
        if conf is None or conf.token != confirmation_token:
            # synthesize confirmation check failure without engine call
            return {"ok": False, "engine_submission": False, "error": "confirmation_mismatch"}
        return self.executor.execute(plan, conf)
