# FulfillIQ V3 architecture

See also `architecture/ARCHITECTURE_DIAGRAMS.md` and `FULFILLIQ_V3_MASTER_SPEC.md`.

## Local baseline

- Synthetic generator → Parquet curated tables → DuckDB analytics views
- Lexical + deterministic fake-embedding retrieval over versioned corpus
- Proposal-first NL-to-SQL with sqlglot AST policy and confirmation binding
- Deterministic incident state machine with read-only tools only
- Immutable offline evaluation reports under `eval/reports/<git-sha>/<timestamp>-<run-id>/`

## Optional AWS adapters (not required for tests)

Configured behind `configs/default.yaml` `aws.enabled=false` by default:

- Amazon Bedrock Runtime `Converse` provider adapter (stubbed until configured)
- Athena / Redshift read-only serving notes in `infra/examples/`
- OpenSearch Serverless / pgvector as managed retrieval options (stretch)

## Safety boundary

No write-capable model tools. No autonomous remediation. Resume metrics only from immutable evidence bundles.
