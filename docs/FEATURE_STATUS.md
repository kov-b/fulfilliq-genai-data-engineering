# Feature status

Buckets: **implemented** (code and tests exist), **measured** (a saved offline run records the number), **simulated** (injected transport or in-memory stand-in; not AWS), **unavailable** (not run, so no claim), **stretch** (not this baseline).

| Feature | Buckets | Evidence |
|---|---|---|
| Synthetic generator + star schema + DQ | implemented, measured | `tests/unit`; generation manifest after `make generate-synthetic-data` |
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
| Live Bedrock / Athena / Redshift / OpenSearch calls | unavailable | `aws.enabled` and `aws.allow_network` default false. No sandbox run. |
| Hosted-model quality | unavailable | offline fake provider; no paid model call |
| Billed cost | unavailable | no price table and no billing export |
| OpenSearch live data plane | unavailable | client not bundled; open gate fails closed |
| AgentCore control-plane provisioning | unavailable | create/update/delete refused; no hosted gateway |
| Bedrock Knowledge Bases as the retriever | stretch | application retrieval remains the tested path |
| Second hosted provider | stretch | not implemented |

Checklist for a future sandbox run: `docs/OPTIONAL_CLOUD_CHECKLIST.md`.
