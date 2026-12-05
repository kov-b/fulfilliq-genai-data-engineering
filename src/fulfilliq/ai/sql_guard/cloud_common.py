"""Shared approval check for optional cloud SQL adapters.

Submission to Athena or Redshift happens only after the same confirmation
and AST re-check the local executor uses. A failed check records
`engine_submission` false and does not call a transport.
"""

from __future__ import annotations

from typing import Any

from fulfilliq.ai.sql_guard.policy import Confirmation, Decision, SqlPlan, SqlPolicy


def reject_unless_approved(
    policy: SqlPolicy,
    plan: SqlPlan,
    confirmation: Confirmation,
    *,
    engine: str,
) -> dict[str, Any] | None:
    if plan.engine != engine:
        return {
            "ok": False,
            "engine_submission": False,
            "aws_call": False,
            "error": "engine_mismatch",
        }
    if not policy.validate_confirmation(plan, confirmation):
        return {
            "ok": False,
            "engine_submission": False,
            "aws_call": False,
            "error": "confirmation_mismatch_or_expired",
        }
    recheck = policy.validate_sql_text(
        plan.sql,
        rationale=plan.rationale,
        expected_metric=plan.expected_metric,
    )
    if recheck.decision != Decision.ALLOW or recheck.plan is None:
        return {
            "ok": False,
            "engine_submission": False,
            "aws_call": False,
            "error": recheck.code,
            "message": recheck.message,
        }
    if recheck.plan.fingerprint != plan.fingerprint or recheck.plan.sql != plan.sql:
        return {
            "ok": False,
            "engine_submission": False,
            "aws_call": False,
            "error": "plan_changed_after_confirmation",
        }
    return None
