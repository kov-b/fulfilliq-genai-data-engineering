"""Single registry of model-visible tools.

Read-only names are the only tools a provider, MCP server, or AgentCore
entry point may expose. Forbidden names are denied even if a caller asks
for them. Approval requests are artifacts; they are not permission to act.
"""

from __future__ import annotations

READ_ONLY_TOOLS = frozenset(
    {
        "search_runbooks",
        "get_catalog",
        "get_quality_results",
        "get_pipeline_run",
        "run_validated_readonly_sql",
        "get_incident_timeline",
        "create_approval_request",
    }
)

FORBIDDEN_TOOLS = frozenset(
    {
        "rerun_pipeline",
        "write_backfill",
        "publish_ticket",
        "alter_table",
        "update_schema",
        "replay_data",
        "disable_quality_rule",
        "admin_tool",
        "shell",
        "exec",
        "run_command",
        "aws_cli",
        "generic_shell",
    }
)
