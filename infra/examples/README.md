# Optional cloud adapter notes

These are least-privilege notes. Nothing here is deployed. The application defaults keep `aws.enabled` and `aws.allow_network` false. See `docs/OPTIONAL_CLOUD_CHECKLIST.md`.

- Athena: dedicated workgroup, encrypted results, scanned-data cancellation, read-only IAM on allowlisted views. The adapter calls `start_query_execution`, `get_query_execution`, `get_query_results`, and `stop_query_execution` only after AST validation and confirmation.
- Redshift: Data API principal with `USAGE`/`SELECT` only on de-identified views. The adapter calls `execute_statement`, `describe_statement`, and `get_statement_result`. It refuses `batch_execute_statement`. `redshift-data:ExecuteStatement` is an IAM Write action even for a logical `SELECT`; database privileges are still required. This repo does not grant them.
- Bedrock: in-Region `converse`; model and inference-profile IDs via config; no cross-Region routing unless explicitly reviewed. Tool calls proposed by the model are not executed inside the provider. Embeddings use the configured body field. Guardrail assessments are not retained.
- OpenSearch: kNN search body with an application-side facility filter. Index, delete, and bulk are refused. The live data-plane client is not bundled, so an open gate still fails closed.
- MCP / AgentCore: in-process read-only tools only. Shell, AWS CLI, and gateway control-plane writes are refused. No hosted gateway is created.
