# FulfillIQ V3

Governed GenAI for **synthetic** fulfillment and warehouse-automation data engineering.

This repository is a local-first portfolio baseline: deterministic synthetic data, DuckDB analytics, citation-first RAG, proposal-first NL-to-SQL, and a read-only incident investigator. It does **not** use Amazon/customer data and makes no production-impact claims.

## Quick start (no AWS / Docker / paid models)

```bash
python3 -m pip install -U pip
python3 -m pip install -e ".[dev]"
# Or: make setup  (uses venv when available, otherwise --user)

make generate-synthetic-data SEED=20261204
make test
make demo-offline SCENARIO=grounded_oee_question
make eval-offline
make report-latest
```

Exact command list: [`docs/SETUP_AND_COMMANDS.md`](docs/SETUP_AND_COMMANDS.md)

## What is implemented

| Capability | Baseline behavior | Boundary |
|---|---|---|
| Data platform | Seeded synthetic events → Parquet star schema → DQ checks → DuckDB marts | Synthetic only |
| RAG | Lexical + fake embeddings; citations or abstention; offline fallback | Retrieved text is untrusted |
| NL-to-SQL | Proposal → sqlglot AST policy → confirmation → DuckDB execute | Read-only allowlisted views |
| Investigator | Deterministic state machine, typed read-only tools | Stops at `PENDING_HUMAN_APPROVAL` / `DENIED` |
| Evaluation | Immutable `eval/reports/<sha>/<timestamp>-<id>/` bundles | Numerators/denominators only from harness |

Feature status: [`docs/FEATURE_STATUS.md`](docs/FEATURE_STATUS.md)

## Safety non-negotiables

- No write-capable model tools (no DDL/DML/IAM/shell/ticket publish)
- Rejected SQL proves `engine_submission=false`
- Prompt/model/config versions recorded in traces and manifests
- Resume bullets only where an evidence bundle supports them (`METRICS_AND_RESUME_EVIDENCE_POLICY.md`)

## Architecture

See [`docs/architecture.md`](docs/architecture.md), [`docs/threat-model.md`](docs/threat-model.md), and [`architecture/ARCHITECTURE_DIAGRAMS.md`](architecture/ARCHITECTURE_DIAGRAMS.md).

## Specification package retained

- `FULFILLIQ_V3_MASTER_SPEC.md`
- `AGENTS.md`
- `METRICS_AND_RESUME_EVIDENCE_POLICY.md`
- `GROK_BUILD_MULTI_AGENT_PROMPT.md`
- `docs/EXECUTION_GUIDE.md`
- `docs/BENCHMARK_AND_EVALUATION_HARNESS.md`
- starter eval fixtures under `eval/datasets/`

## Optional AWS

Adapters for Bedrock, Athena, Redshift, OpenSearch, MCP, and AgentCore are implemented and covered by offline contract tests. Defaults are `aws.enabled=false` and `aws.allow_network=false`, so tests and demos make no AWS call and need no credentials. Injected transports and the in-memory vector index are simulated, not live cloud behavior. Hosted-model quality and billed cost are unavailable. Checklist: [`docs/OPTIONAL_CLOUD_CHECKLIST.md`](docs/OPTIONAL_CLOUD_CHECKLIST.md). Notes: `infra/examples/`.

## Synthetic-data limitation

All events, incidents, identities, metrics, and benchmark outcomes are synthetic. Demonstrated behavior is for the recorded configuration only.
