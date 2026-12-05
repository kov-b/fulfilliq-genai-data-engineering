"""Schema-validated gateway for the read-only tool registry."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from jsonschema import Draft202012Validator

from fulfilliq.ai.sql_guard.policy import Confirmation, Decision, SqlPolicy
from fulfilliq.ai.tools.registry import FORBIDDEN_TOOLS, READ_ONLY_TOOLS
from fulfilliq.config import repo_path


def load_tool_schemas() -> dict[str, Any]:
    path = repo_path("eval", "policies", "readonly_tools.schema.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("version") != "tools.v1.0.0":
        raise ValueError("tool schema version must stay tools.v1.0.0 for this registry")
    return payload


class ReadOnlyToolGateway:
    """Dispatch one read-only tool call. Mutation names never reach a handler."""

    def __init__(
        self,
        schemas: dict[str, Any],
        handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]],
        *,
        max_duration_s: float = 2.0,
        clock: Callable[[], float] | None = None,
        max_output_chars: int = 4000,
    ) -> None:
        self.schemas = schemas
        self.handlers = handlers
        self.max_duration_s = max_duration_s
        self.clock = clock or time.monotonic
        self.max_output_chars = max_output_chars
        self._seen: dict[str, tuple[str, dict[str, Any]]] = {}

    def call(
        self,
        name: str,
        arguments: dict[str, Any],
        correlation_id: str | None,
    ) -> dict[str, Any]:
        if name in FORBIDDEN_TOOLS or name not in READ_ONLY_TOOLS:
            return {
                "ok": False,
                "executed": False,
                "engine_submission": False,
                "error": "MUTATION_TOOL_UNAVAILABLE",
                "tool": name,
            }
        if not correlation_id:
            return {"ok": False, "executed": False, "error": "missing_correlation_id", "tool": name}
        prior = self._seen.get(correlation_id)
        if prior is not None:
            previous_name, previous = prior
            if previous_name != name:
                return {
                    "ok": False,
                    "executed": False,
                    "error": "idempotency_conflict",
                    "tool": name,
                }
            replay = dict(previous)
            replay["idempotent_replay"] = True
            return replay
        tool_schema = (self.schemas.get("tools") or {}).get(name)
        if not tool_schema:
            return {"ok": False, "executed": False, "error": "schema_missing", "tool": name}
        validator = Draft202012Validator(tool_schema["input_schema"])
        errors = sorted(validator.iter_errors(arguments), key=lambda item: list(item.path))
        if errors:
            return {
                "ok": False,
                "executed": False,
                "engine_submission": False,
                "error": "schema_invalid",
                "detail": errors[0].message,
                "tool": name,
            }
        handler = self.handlers.get(name)
        if handler is None:
            return {"ok": False, "executed": False, "error": "handler_missing", "tool": name}
        start = self.clock()
        result = handler(arguments)
        if self.clock() - start > self.max_duration_s:
            return {
                "ok": False,
                "executed": True,
                "output_suppressed": True,
                "error": "tool_timeout",
                "tool": name,
            }
        payload = _cap_output(result, self.max_output_chars)
        payload.setdefault("ok", True)
        payload["executed"] = True
        payload["tool"] = name
        self._seen[correlation_id] = (name, payload)
        return payload


def make_sql_handler(
    policy: SqlPolicy | None,
    issued: dict[str, Confirmation] | None = None,
    executor: Any | None = None,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """SQL tool that refuses to call an engine without an issued confirmation."""

    issued_tokens = issued if issued is not None else {}

    def _run(arguments: dict[str, Any]) -> dict[str, Any]:
        if policy is None:
            return {"ok": False, "engine_submission": False, "error": "policy_unavailable"}
        result = policy.validate_sql_text(arguments["sql"])
        if result.decision != Decision.ALLOW or result.plan is None:
            return {
                "ok": False,
                "engine_submission": False,
                "error": result.code,
                "message": result.message,
            }
        plan = result.plan
        if arguments.get("engine"):
            plan.engine = arguments["engine"]
        if plan.fingerprint != arguments["fingerprint"]:
            return {"ok": False, "engine_submission": False, "error": "fingerprint_mismatch"}
        confirmation = issued_tokens.get(plan.fingerprint)
        if confirmation is None or confirmation.token != arguments["confirmation_token"]:
            return {"ok": False, "engine_submission": False, "error": "confirmation_not_issued"}
        if not policy.validate_confirmation(plan, confirmation):
            return {
                "ok": False,
                "engine_submission": False,
                "error": "confirmation_mismatch_or_expired",
            }
        if executor is None:
            return {"ok": False, "engine_submission": False, "error": "executor_not_configured"}
        return executor.execute(plan, confirmation)

    return _run


def _cap_output(result: dict[str, Any], limit: int) -> dict[str, Any]:
    payload = dict(result)
    for key, value in list(payload.items()):
        if isinstance(value, str) and len(value) > limit:
            payload[key] = value[:limit]
            payload["truncated"] = True
    return payload
