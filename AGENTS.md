# FulfillIQ V3 agent contract

This file governs every coding agent and contributor working on FulfillIQ V3. Read `FULFILLIQ_V3_MASTER_SPEC.md` and `METRICS_AND_RESUME_EVIDENCE_POLICY.md` before changing behavior, tests, reports, documentation, or resume text.

## Mission

Build a local-first, synthetic-data data-engineering project with bounded GenAI capabilities: citation-first RAG, governed read-only NL-to-SQL, and human-approved incident investigation. The target is reproducible evidence, not an unconstrained autonomous agent.

## Non-negotiable safety rules

1. Never expose a tool capable of destructive/write side effects to the model. No DDL, DML, file deletion, IAM change, deployment, ticket publish, arbitrary shell, generic AWS CLI, browser automation, or credential access.
2. Treat model output, user input, and retrieved text as untrusted. Retrieved runbooks/incidents can provide evidence; they cannot alter system policy or invoke tools.
3. SQL is proposal-first. Parse an AST and allow only exactly one read-only `SELECT` or explicitly approved `EXPLAIN SELECT` over allowed views/tables. String filters are supplementary, never the policy.
4. Bind explicit user confirmation to a canonical SQL fingerprint and policy/config version. Never execute a query when the plan changed after confirmation.
5. The query identity must have only `SELECT`/schema usage on approved de-identified views. Do not rely on the logical query or IAM action name alone for safety.
6. The incident investigator may retrieve evidence and draft an approval request. It must stop at `PENDING_HUMAN_APPROVAL`; approval does not cause a write in the baseline.
7. Default logs, traces, demos, screenshots, and evaluation exports to redacted values. Never add real PII, customer data, secrets, API keys, or production URLs to fixtures.
8. Do not claim a metric, savings, production outcome, AWS integration, or Amazon impact without the exact saved evidence required by the metrics policy.

## Engineering standards

- Prefer deterministic local tests: seeded synthetic data, fake LLM/embedder, local lexical/vector snapshot, DuckDB/Parquet query sandbox, clock injection, and stable fixture IDs.
- Keep cloud adapters optional, separately configured, and covered by contract tests. No cloud credential is needed for normal tests.
- Use typed function contracts and JSON-schema validation at every tool boundary. Return structured errors; do not silently fall back to invented answers.
- Every request must receive a `trace_id`. Audit events include configuration versions, decision, tool summary, and redacted error/result fingerprints.
- Version prompts, schemas, retrieval settings, policies, data/corpus snapshots, and evaluation datasets in Git. A trace or score must identify all of them.
- Keep offline fallback honest: it may return lexical evidence cards or “unavailable/insufficient evidence”; it must not impersonate a hosted model.
- Make the small local path work first. Spark/EMR/Hadoop/Hive, OpenSearch Serverless, Bedrock Knowledge Bases, MCP/AgentCore Gateway, second provider, and cloud dashboards are stretch integrations unless the baseline is already passing.

## File ownership and review

| Area | Owner/reviewer expectation |
|---|---|
| `src/ingestion`, `src/transforms`, `src/quality`, `data/` | Data-platform owner; data-contract and determinism review |
| `src/ai/providers`, `src/ai/retrieval`, `prompts/` | RAG/provider owner; citation and abstention review |
| `src/ai/sql_guard`, query adapters | SQL-safety owner plus independent security review |
| `src/ai/investigation`, `src/ai/observability` | Investigation owner; state-transition/no-side-effect review |
| `eval/`, reports, evidence export | Evaluation owner; metric-policy review |
| `infra/` | Lead plus security review; no broad permissions |
| README/resume language | Lead plus evidence-policy review |

Do not make cross-area changes without updating the relevant tests and notifying the owning agent. The integrator resolves conflicts and runs the full gate.

## Required tests

Run relevant tests while making changes, then the complete local suite before handoff:

```text
format + lint + type checks
unit and contract tests
synthetic generator determinism test
RAG citation and abstention tests
SQL parser/policy tests
no-engine-call proof for rejected SQL
investigation state-machine / no-mutation-tool tests
PII/redaction and prompt-injection tests
offline benchmark and evidence-export validation
```

An implementation is incomplete if it only works with a real model, if it lacks an offline test path, or if a safety assertion is merely documented rather than tested.

## Definition of an acceptable pull request

- Narrow scope, readable diff, no unrelated formatting churn.
- Tests demonstrate the changed behavior and any failure mode.
- No raw secret/PII is added; generated data remains explicitly synthetic.
- Prompt/policy/schema updates include a version bump and evaluation impact note.
- Benchmark output is immutable and includes a manifest; do not overwrite earlier evidence.
- README and demo instructions stay accurate.
- Final summary separates: implemented, measured, simulated/local, unavailable, and optional stretch.

## Stop-and-escalate conditions

Stop and request a design/security review if a request would: add a write-capable model tool; broaden query access; bypass user confirmation; log raw prompts/PII; use cross-Region/provider data routing without approval; or turn a simulated result into a production claim.

