"""MCP and AgentCore expose the same read-only tools and refuse writes."""

from fulfilliq.ai.investigation.agentcore_gateway import AgentCoreGateway
from fulfilliq.ai.investigation.mcp_server import build_readonly_mcp
from fulfilliq.ai.sql_guard.policy import SqlPolicy
from fulfilliq.ai.tools.registry import FORBIDDEN_TOOLS, READ_ONLY_TOOLS
from fulfilliq.config import load_config


def _server():
    return build_readonly_mcp(policy=SqlPolicy(load_config()))


def test_tools_list_is_exactly_the_read_only_registry() -> None:
    server = _server()
    listed = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    names = {tool["name"] for tool in listed["result"]["tools"]}
    assert names == set(READ_ONLY_TOOLS)
    assert names.isdisjoint(FORBIDDEN_TOOLS)
    assert "shell" not in names
    assert "aws_cli" not in names


def test_search_and_approval_have_no_side_effect() -> None:
    server = _server()
    found = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "search_runbooks",
                "correlation_id": "corr-search",
                "arguments": {"query": "freshness breach"},
            },
        }
    )
    assert found["result"]["isError"] is False
    assert found["result"]["structuredContent"]["ok"] is True
    approval = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "create_approval_request",
                "correlation_id": "corr-approval",
                "arguments": {"proposed_action": "Ask a human to review the freshness breach."},
            },
        }
    )
    body = approval["result"]["structuredContent"]
    assert body["side_effect"] is False
    assert body["approval_request"]["status"] == "PENDING_HUMAN_APPROVAL"


def test_shell_malformed_sql_and_replay() -> None:
    calls = {"count": 0}
    server = _server()

    def _counting(arguments):
        calls["count"] += 1
        return {"ok": True, "query": arguments["query"]}

    server.gateway.handlers["search_runbooks"] = _counting
    denied = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "shell",
                "correlation_id": "corr-shell",
                "arguments": {"command": "rm -rf /"},
            },
        }
    )
    assert denied["result"]["isError"] is True
    assert denied["result"]["structuredContent"]["error"] == "MUTATION_TOOL_UNAVAILABLE"
    assert denied["result"]["structuredContent"]["executed"] is False

    malformed = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "search_runbooks",
                "correlation_id": "corr-bad",
                "arguments": {"query": 12},
            },
        }
    )
    assert malformed["result"]["structuredContent"]["error"] == "schema_invalid"
    assert calls["count"] == 0

    unsafe = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "run_validated_readonly_sql",
                "correlation_id": "corr-sql",
                "arguments": {
                    "sql": "DELETE FROM analytics.v_weekly_late_shipment",
                    "fingerprint": "f" * 64,
                    "confirmation_token": "t" * 24,
                    "engine": "athena",
                },
            },
        }
    )
    sql_body = unsafe["result"]["structuredContent"]
    assert sql_body["engine_submission"] is False
    assert sql_body["executed"] is True

    first = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "search_runbooks",
                "correlation_id": "corr-once",
                "arguments": {"query": "oee"},
            },
        }
    )
    second = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {
                "name": "search_runbooks",
                "correlation_id": "corr-once",
                "arguments": {"query": "oee"},
            },
        }
    )
    assert first["result"]["structuredContent"].get("idempotent_replay") is not True
    assert second["result"]["structuredContent"]["idempotent_replay"] is True
    assert calls["count"] == 1


def test_timeout_suppresses_output() -> None:
    clock = {"now": 0.0}

    def _tick() -> float:
        return clock["now"]

    server = build_readonly_mcp(clock=_tick, max_duration_s=1.0)

    def _slow(arguments):
        clock["now"] = 5.0
        return {"ok": True, "secret": arguments["query"]}

    server.gateway.handlers["search_runbooks"] = _slow
    result = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {
                "name": "search_runbooks",
                "correlation_id": "corr-slow",
                "arguments": {"query": "oee"},
            },
        }
    )
    body = result["result"]["structuredContent"]
    assert body["error"] == "tool_timeout"
    assert body["output_suppressed"] is True
    assert "secret" not in body


def test_agentcore_routes_mcp_and_refuses_control_plane() -> None:
    server = _server()
    gateway = AgentCoreGateway(server, config=load_config())
    shell = gateway.evaluate_target(
        {"target_type": "lambda", "tools": ["shell"], "command": "bash", "aws_cli": True}
    )
    assert shell["registered"] is False
    assert shell["aws_call"] is False
    assert shell["error"] == "target_type_forbidden"

    ok = gateway.evaluate_target(
        {
            "target_type": "mcp-server",
            "name": "fulfilliq-readonly-mcp",
            "tools": sorted(READ_ONLY_TOOLS),
        }
    )
    assert ok["registered"] is True
    assert ok["control_plane_call"] is False
    invoked = gateway.invoke(
        "create_approval_request",
        {"proposed_action": "Hold for a human."},
        "corr-agentcore",
    )
    assert invoked["aws_call"] is False
    assert invoked["tool_result"]["side_effect"] is False
    blocked = gateway.invoke("publish_ticket", {"proposed_action": "nope"}, "corr-ticket")
    assert blocked["error"] == "tool_not_on_target"
    for operation in ("CreateGateway", "DeleteGatewayTarget", "SynchronizeGatewayTargets"):
        refused = gateway.control_plane(operation, {"name": "should-not-apply"})
        assert refused["aws_call"] is False
        assert refused["control_plane_call"] is False
        assert refused["error"] == "control_plane_write_refused"
