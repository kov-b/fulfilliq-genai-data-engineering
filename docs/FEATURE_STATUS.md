# Feature status

Buckets: **implemented** (code and tests exist), **measured** (a saved offline run records the number), **simulated** (injected transport or in-memory stand-in; not AWS), **unavailable** (not run, so no claim), **stretch** (not this baseline).

| Feature | Buckets | Evidence |
|---|---|---|
| Synthetic generator + star schema + DQ | implemented, measured | `tests/unit`; generation manifest after `make generate-synthetic-data` |
| Schema + PSI drift detection | implemented, measured | `tests/unit/test_drift.py`; drift suite in the offline eval (120-day synthetic history) |
| SQL policy v1.1.0 hardening | implemented, measured | `tests/unit/test_sql_policy_hardening.py`; 70-case SQL safety suite in the offline eval |
| Packline Redshift profile | implemented, simulated | `tests/contract/test_packline_redshift_profile.py`. Injected transport only. |
| DuckDB analytics marts | implemented, measured | local Parquet/DuckDB; offline eval |
| Citation-first RAG + abstention + offline fallback | implemented, measured | offline eval scorecard |
| Governed NL-to-SQL + no-engine-call rejects | implemented, measured | offline eval and adversarial tests |
| Incident investigator approval gate | implemented, measured | offline eval scorecard |
| Bedrock Converse + embeddings adapter | implemented, simulated | `tests/unit/test_bedrock_adapter.py`. Injected transport only. |
| Athena read-only adapter | implemented, simulated | `tests/unit/test_cloud_sql_adapters.py` |
| Redshift Data API read-only adapter | implemented, simulated | same cloud SQL contract tests. `batch_execute_statement` refused. |
| OpenSearch kNN adapter | implemented, simulated | in-memory index in `tests/unit/test_opensearch_adapter.py` |
| MCP read-only server | implemented | `tests/contract/test_mcp_agentcore.py`. In-process JSON-RPC, no port. |
| AgentCore Gateway runtime entry | implemented, simulated | same contract test. Local MCP dispatch only. |
| Live Bedrock / Athena / Redshift / OpenSearch calls | unavailable | Credential preflight 2026-12-04 (America/New_York): `aws` was not on PATH, so `aws sts get-caller-identity` and `aws configure list` did not run. No CLI profile and no ambient role or credential environment variables. No Bedrock, Athena, Redshift, or OpenSearch call. `aws.enabled` and `aws.allow_network` stay false. |
| Hosted-model quality | unavailable | not measured; offline fake provider only |
| Billed cost | unavailable | not measured; no price table and no billing export |
| OpenSearch live data plane | unavailable | client not bundled; open gate fails closed. Not called. |
| AgentCore control-plane provisioning | unavailable | left unchanged. `agentcore.gateway_arn` is null. create/update/delete stay refused. |
| Bedrock Knowledge Bases as the retriever | stretch | application retrieval remains the tested path |
| Second hosted provider | stretch | not implemented |

Checklist for a future sandbox run: `docs/OPTIONAL_CLOUD_CHECKLIST.md`.

## Live-adapter preflight (2026-12-04, America/New_York)

Stopped before any AWS API call. An AWS CLI profile or ambient role is missing: the `aws` command was not installed, there was no shared credentials or config file, and no credential environment variables were set. Caller account id is unavailable. Bedrock, Athena, Redshift, and OpenSearch did not respond. Hosted-model quality and billed cost were not measured. MCP and AgentCore provisioning were not changed.
