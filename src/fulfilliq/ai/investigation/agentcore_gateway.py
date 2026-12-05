"""Local Amazon Bedrock AgentCore Gateway entry point.

The runtime path forwards MCP tool calls through the read-only server.
Control-plane creates, updates, and deletes are refused, including when
network access is configured. A shell, AWS CLI, or non-MCP target is not
registered. This module does not provision a hosted gateway.
"""

from __future__ import annotations

from typing import Any

from fulfilliq.ai.investigation.mcp_server import ReadOnlyMcpServer
from fulfilliq.ai.tools.registry import FORBIDDEN_TOOLS, READ_ONLY_TOOLS

CONTROL_PLANE_OPERATIONS = frozenset(
    {
        "CreateGateway",
        "UpdateGateway",
        "DeleteGateway",
        "CreateGatewayTarget",
        "UpdateGatewayTarget",
        "DeleteGatewayTarget",
        "SynchronizeGatewayTargets",
    }
)


class AgentCoreGateway:
    def __init__(self, mcp: ReadOnlyMcpServer, *, config: dict[str, Any] | None = None) -> None:
        aws = (config or {}).get("aws") or {}
        agentcore = aws.get("agentcore") or {}
        self.mcp = mcp
        self.gateway_arn = agentcore.get("gateway_arn")
        self.target_name = agentcore.get("target_name") or "fulfilliq-readonly-mcp"
        self.target: dict[str, Any] | None = None

    def evaluate_target(self, spec: dict[str, Any]) -> dict[str, Any]:
        target_type = spec.get("target_type")
        tools = list(spec.get("tools") or [])
        refused = {
            "ok": False,
            "registered": False,
            "aws_call": False,
            "control_plane_call": False,
        }
        if target_type != "mcp-server":
            return {**refused, "error": "target_type_forbidden"}
        if spec.get("command") or spec.get("shell") or spec.get("aws_cli"):
            return {**refused, "error": "shell_forbidden"}
        if any(name in FORBIDDEN_TOOLS or name not in READ_ONLY_TOOLS for name in tools):
            return {**refused, "error": "tool_not_allowlisted"}
        self.target = {
            "target_type": "mcp-server",
            "name": spec.get("name") or self.target_name,
            "tools": tools,
        }
        return {
            "ok": True,
            "registered": True,
            "aws_call": False,
            "control_plane_call": False,
            "target": self.target,
        }

    def invoke(self, tool: str, arguments: dict[str, Any], correlation_id: str) -> dict[str, Any]:
        if self.target is None:
            return {"ok": False, "aws_call": False, "error": "target_not_registered"}
        if tool not in set(self.target.get("tools") or []):
            return {
                "ok": False,
                "aws_call": False,
                "error": "tool_not_on_target",
                "engine_submission": False,
            }
        response = self.mcp.handle(
            {
                "jsonrpc": "2.0",
                "id": correlation_id,
                "method": "tools/call",
                "params": {
                    "name": tool,
                    "arguments": arguments,
                    "correlation_id": correlation_id,
                },
            }
        )
        assert response is not None
        structured = (response.get("result") or {}).get("structuredContent") or {}
        return {
            "ok": bool(structured.get("ok")),
            "aws_call": False,
            "control_plane_call": False,
            "gateway_arn": self.gateway_arn,
            "tool_result": structured,
        }

    def control_plane(
        self,
        operation: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        del payload
        known = operation in CONTROL_PLANE_OPERATIONS
        return {
            "ok": False,
            "aws_call": False,
            "control_plane_call": False,
            "error": "control_plane_write_refused",
            "operation": operation,
            "recognized": known,
        }
