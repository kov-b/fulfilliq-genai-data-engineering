# FulfillIQ architecture

See also `architecture/ARCHITECTURE_DIAGRAMS.md`, `docs/data-model.md`, and `docs/threat-model.md`.

## Local baseline

- Synthetic generator → Parquet curated tables → DuckDB analytics views
- Lexical + deterministic fake-embedding retrieval over versioned corpus
- Proposal-first NL-to-SQL with sqlglot AST policy and confirmation binding
- Deterministic incident state machine with read-only tools only
- Immutable offline evaluation reports under `eval/reports/<git-sha>/<timestamp>-<run-id>/`

## Optional AWS adapters (not required for tests)

`configs/default.yaml` keeps `aws.enabled=false` and `aws.allow_network=false`. Unit tests inject an in-memory transport or use the local stand-in. That path sets `aws_call` false. A live client is constructed only when the gate is open (enabled, allow network, region, reviewed cross-Region setting, and a credential signal). Missing any of those fails closed and does not call AWS.

- Amazon Bedrock Runtime `converse` and a configurable embedding `invoke_model` body. Guardrails do not authorize tools. The provider does not execute tool calls.
- Athena `start_query_execution` / `get_query_execution` / `get_query_results`, pinned to a workgroup, with scanned-bytes cancellation.
- Redshift Data API `execute_statement` / `describe_statement` / `get_statement_result` for one SELECT. Batch execute is refused. IAM still classifies `ExecuteStatement` as Write; the adapter does not grant database privileges.
- OpenSearch kNN request builder plus an in-memory simulated index. Index/delete/bulk are refused. The live data-plane client is not bundled.
- Read-only MCP server and a local AgentCore Gateway entry over the same tool registry. Control-plane writes are refused.

pgvector is a read-only SELECT builder, not an executed engine. Bedrock Knowledge Bases are not a replacement for the application retriever.

## Safety boundary

No write-capable model tools. No autonomous remediation. Reported metrics come only from immutable evaluation reports.
