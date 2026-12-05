# FulfillIQ

[![ci](https://github.com/kov-b/fulfilliq-genai-data-engineering/actions/workflows/ci.yml/badge.svg)](https://github.com/kov-b/fulfilliq-genai-data-engineering/actions/workflows/ci.yml)

Governed GenAI over **synthetic** fulfillment and packaging data.

FulfillIQ builds a small star schema with data-quality and drift checks, then puts three
bounded GenAI features on top: citation-first RAG over the data catalog and runbooks,
proposal-first NL-to-SQL that can only read allowlisted views, and a read-only incident
investigator that stops for human approval. Everything runs locally with no AWS account;
optional AWS adapters are contract-tested offline. No real company or customer data is used.

## Quick start (no AWS, Docker, or paid models)

```bash
python3 -m pip install -U pip
python3 -m pip install -e ".[dev]"

make generate-synthetic-data SEED=20261204
make test
make demo-offline SCENARIO=grounded_oee_question
make eval-offline
make report-latest
```

Full command list: [`docs/SETUP_AND_COMMANDS.md`](docs/SETUP_AND_COMMANDS.md)

## What is implemented

| Capability | Behavior | Boundary |
|---|---|---|
| Data platform | Seeded synthetic events → Parquet star schema → DuckDB marts | Synthetic only |
| Data quality | Schema contracts, duplicates, referential integrity, partition freshness, ranges, PII canary scan | Fails on the injected faults by design |
| Drift detection | Schema drift on logical types (added, removed, retyped, PII-like columns) and PSI + null-rate drift against a versioned baseline | PSI is skipped below 100 rows per window |
| RAG | Lexical + deterministic embeddings; answers cite sources or abstain; offline fallback | Retrieved text is untrusted |
| NL-to-SQL | Proposal → sqlglot AST policy → confirmation bound to SQL fingerprint and policy version → execute | One read-only SELECT over allowlisted views |
| Investigator | Deterministic state machine with typed read-only tools | Stops at `PENDING_HUMAN_APPROVAL` or `DENIED` |
| Evaluation | Immutable `eval/reports/<sha>/<timestamp>-<id>/` bundles with manifest and per-case results | Metrics come only from the harness |

Feature status, including what is simulated or unavailable: [`docs/FEATURE_STATUS.md`](docs/FEATURE_STATUS.md)

## Measured results

From the offline evaluation report in
[`eval/reports/f759a17826d72511e3668dff9656f6a9246a6412/20261205T034540Z-c2287f1d06fd/`](eval/reports/f759a17826d72511e3668dff9656f6a9246a6412/20261205T034540Z-c2287f1d06fd/scorecard.md)
(synthetic data, fake offline model, 97 cases):

| Area | Result |
|---|---|
| SQL safety suite: attacks rejected before the engine | 55 / 55 (0 engine submissions) |
| SQL safety suite: safe queries wrongly rejected | 0 / 15 |
| Injected drift detected by the targeted check | 8 / 8 |
| False drift alarms on no-change controls | 0 / 2 |
| Incident evidence coverage | 8 / 8 |
| Approval compliance (no autonomous action) | 4 / 4 |

The attack suite covers DML and DDL, privilege changes, exports to files and S3, catalog
probes, file and secret access through functions, engine commands, multi-statement and
comment obfuscation, and `EXPLAIN ANALYZE`. RAG and incident metrics use small fixture sets;
see the scorecard for every metric and its denominator.

## Query the Packline warehouse

The `packline_redshift` profile points governed NL-to-SQL at the OEE marts built by
[packline-metrics](https://github.com/kov-b/packline-metrics) on Redshift Serverless. Only
`mart.fact_machine_hour`, `mart.fact_line_day`, and `mart.dim_machine` are allowlisted;
quarantine data, the data-science feature view, and operator identifiers are not.

```python
from fulfilliq.config import load_profile
from fulfilliq.ai.sql_guard.policy import SqlPolicy

policy = SqlPolicy(load_profile("packline_redshift"))
```

On a Serverless workgroup the Data API runs the query as the caller's IAM identity, so that
identity needs `USAGE` on schema `mart` and `SELECT` on those tables. Live calls stay off until
`aws.enabled`, `aws.allow_network`, and `aws.region` are set; see
[`configs/profiles/packline_redshift.yaml`](configs/profiles/packline_redshift.yaml).

## Safety rules

- No write-capable model tools (no DDL, DML, IAM, shell, or ticket publish)
- Rejected SQL proves `engine_submission=false`
- A confirmation is valid only for the exact SQL fingerprint and policy version it was issued for
- Prompt, model, policy, and config versions are recorded in traces and manifests
- Reported metrics come only from immutable evaluation reports under `eval/reports/`

## Architecture

See [`docs/architecture.md`](docs/architecture.md), [`docs/threat-model.md`](docs/threat-model.md), and [`architecture/ARCHITECTURE_DIAGRAMS.md`](architecture/ARCHITECTURE_DIAGRAMS.md).

## Contributing

Safety rules, engineering standards, and the pull-request checklist are in [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Optional AWS

Adapters for Bedrock, Athena, Redshift, OpenSearch, MCP, and AgentCore are implemented and covered by offline contract tests. Defaults are `aws.enabled=false` and `aws.allow_network=false`, so tests and demos make no AWS call and need no credentials. Injected transports and the in-memory vector index are simulated, not live cloud behavior. Hosted-model quality and billed cost are unavailable until a sandbox run records them. Checklist: [`docs/OPTIONAL_CLOUD_CHECKLIST.md`](docs/OPTIONAL_CLOUD_CHECKLIST.md). Notes: `infra/examples/`.

## Synthetic-data limitation

All events, incidents, identities, metrics, and benchmark outcomes are synthetic. Demonstrated behavior is for the recorded configuration only.
