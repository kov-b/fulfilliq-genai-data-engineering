# Feature status

| Feature | Status | Evidence |
|---|---|---|
| Synthetic generator + star schema + DQ | implemented + tested | `tests/unit`, `data/generation_manifest.json` after `make generate-synthetic-data` |
| DuckDB analytics marts | implemented + tested | local Parquet/DuckDB |
| Citation-first RAG + abstention + offline fallback | implemented + measured (offline) | eval scorecard |
| Governed NL-to-SQL + no-engine-call rejects | implemented + measured (offline) | eval scorecard / adversarial |
| Incident investigator approval gate | implemented + measured (offline) | eval scorecard |
| Bedrock / Athena / Redshift / OpenSearch | simulated/unavailable locally | adapters stubbed; no credentials required |
| MCP / AgentCore Gateway | stretch / not implemented | — |
| Hosted-model quality / billed cost | unavailable | offline fake provider |
