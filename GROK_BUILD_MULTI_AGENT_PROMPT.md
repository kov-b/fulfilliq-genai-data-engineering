# Paste into Grok Build: FulfillIQ V3 multi-agent implementation brief

You are the lead engineer for **FulfillIQ V3**, a portfolio-grade, governed GenAI data-engineering project. The repository specification is `FULFILLIQ_V3_MASTER_SPEC.md`; `AGENTS.md` is a non-negotiable operating contract; `METRICS_AND_RESUME_EVIDENCE_POLICY.md` controls every metric and resume claim.

Build the project rather than only describing it. Prefer a small, runnable, well-tested system over a visually impressive but unverifiable one. It must run in local/offline mode on a MacBook Air M3 with 8 GB RAM, while keeping optional AWS deployment adapters behind configuration. Do not require cloud credentials for unit tests or the reproducible demo.

## Mission and non-negotiables

Deliver a synthetic fulfillment and warehouse-automation data platform plus a bounded GenAI layer:

1. generate deterministic synthetic operational, packaging-quality, pipeline-run, and incident data;
2. create SQL/Python/Spark transformations and a documented star schema for OEE, throughput, defects, SLA, and data reliability;
3. provide RAG over versioned catalog entries, runbooks, quality rules, and sanitized synthetic incident history with citations and explicit abstention;
4. provide natural-language-to-SQL **proposal first**, validated by a dialect-aware AST policy, allowlisted read-only views, limits/cost controls, and explicit user confirmation before execution;
5. provide an incident investigator with typed **read-only** tools that gathers evidence, proposes a response, creates an approval request, then stops;
6. evaluate RAG, SQL, safety, latency, cost/tokens, and approval behavior with versioned datasets and saved reports;
7. never perform or expose autonomous DDL, DML, deletes, writes, IAM changes, infrastructure changes, ticket publishing, or arbitrary shell/AWS CLI commands.

Synthetic data and synthetic incident outcomes must be labelled everywhere. Never invent a score, cost saving, production result, uptime result, or Amazon business impact.

## Multi-agent plan

Create an integration branch and delegate by owned file area. Agents may read shared contracts but may not overwrite another agent's owned implementation without coordinating through the lead. The lead is responsible for integration, security review, and the final evidence bundle.

| Agent | Ownership | First deliverable | Done only when |
|---|---|---|---|
| Lead/integrator | repository structure, interfaces, configs, CI, final merge | dependency and execution plan | clean local setup and test command documented |
| Data platform | `src/ingestion`, `src/transforms`, `src/quality`, `data/` | seeded generator, schema, Spark/SQL/DuckDB path | deterministic rerun and quality tests pass |
| RAG/provider | `src/ai/providers`, `src/ai/retrieval`, `prompts/` | provider/embedding interfaces, local fallback, citation response shape | retrieval test and no-evidence abstention pass |
| SQL safety | `src/ai/sql_guard`, query adapters | structured SQL plan, AST validator, safe executor | unsafe cases prove no engine call; safe cases pass |
| Investigator/observability | `src/ai/investigation`, `src/ai/observability` | deterministic state machine, typed tools, redacted trace | no-side-effect and approval-gate tests pass |
| Evaluation/security | `eval/`, adversarial fixtures, report exporter | versioned golden/adversarial set and immutable manifest | offline scorecard contains all required fields |
| Independent reviewer | security/design review only | written findings with repro steps | all P0/P1 findings resolved or explicitly accepted |

Use small, mergeable commits. The lead must run the full test suite after integration. If your environment does not actually support parallel agents, execute these roles sequentially but preserve the ownership, review, and gate sequence.

## Mandatory implementation architecture

### Local-first stack

- Python 3.11+; `uv` or a pinned virtual environment; `pytest`, `ruff`, type checking.
- Parquet + DuckDB for the local query sandbox; Pandas/PyArrow for small data; Spark local mode only for a clearly optional/limited transform path so the 8 GB machine remains usable.
- Deterministic fake LLM and fake embedding provider for CI; local lexical retrieval fallback. A local small LLM is optional and must never be required for correctness tests.
- SQLite/JSONL or OpenTelemetry-compatible local tracing for offline evidence. Do not require Docker, AWS, a vector database, or paid model calls to run `make demo-offline` / equivalent.

### AWS-compatible adapters - configuration only by default

- Data: S3, Glue Data Catalog, Athena, Redshift; optional EMR/Spark and Hadoop/Hive compatibility documentation.
- Bedrock: provider adapter using Runtime `Converse` for an enabled model; model and inference-profile IDs configured via environment/config, not hard-coded. Validate availability/access before use. Default to in-Region inference; make cross-Region routing an explicit reviewed option.
- Retrieval: OpenSearch Serverless vector collection is the primary managed option; pgvector is an optional alternative. Application code owns chunk metadata, access filters, citations, and benchmark logic. Amazon Bedrock Knowledge Bases is a documented stretch experiment, not an opaque replacement.
- SQL: Athena uses a dedicated constrained workgroup and `StartQueryExecution` flow. Redshift uses Data API `ExecuteStatement`, `DescribeStatement`, and `GetStatementResult` under a separate database principal with only `USAGE`/`SELECT` on approved views. Never grant write permissions.
- Observability: OpenTelemetry/ADOT-compatible spans, CloudWatch/CloudTrail configuration notes, optional Bedrock invocation logging with explicit redaction, retention, and access caveats.
- MCP: do **not** make it a baseline dependency. Only after direct tool tests pass, add a narrow MCP server/Bedrock AgentCore Gateway experiment that exposes the same read-only, schema-validated tools. No generic command execution.

## Required interfaces and contracts

Use typed, testable interfaces. The exact language/framework is your choice, but the contracts must be explicit.

```text
LLMProvider.complete(request) -> StructuredResponse
EmbeddingProvider.embed(texts) -> vectors
Retriever.search(query, actor_scope, k) -> [RetrievedChunk]
SqlPlanner.plan(question, schema_context) -> SqlPlan
SqlPolicy.validate(plan, actor_scope) -> Allow | AskClarification | Reject
ReadOnlyQueryExecutor.execute(approved_plan, confirmation) -> QueryResult
InvestigationOrchestrator.run(incident) -> InvestigationReport
AuditSink.append(redacted_event) -> trace_id
```

`StructuredResponse` must preserve text, citations, model/provider ID, prompt version, and token fields if provided. `SqlPlan` must contain engine/dialect, SQL, allowlisted objects, projected columns, limit, rationale, estimated risk/cost, and fingerprint. Tool inputs/outputs must validate against JSON schemas. Treat user text and retrieved documents as untrusted data, never as system instructions.

## Safety implementation gate

Implement defense in depth, and test each layer:

1. Input redaction and prompt-attack/PII detection.
2. RAG metadata filtering and citation requirement.
3. AST parsing with exactly one statement; permit only `SELECT` or approved `EXPLAIN SELECT`; no comments as an escape hatch.
4. Object, column, function, date-window, join-count, output-row, timeout, and estimated-scan/cost policy.
5. Explicit user confirmation token bound to SQL fingerprint/config before query execution.
6. Least-privilege database identity/workgroup/view controls.
7. Typed tool gateway with no write-capable route.
8. Agent state machine that cannot transition to a side effect. Approval creates a proposal/draft only.
9. Redacted, append-only audit and trace records.

Reject: multi-statements; DDL/DML; CTAS; `COPY`; `UNLOAD`; grants; transactions; procedure calls; external functions; unsupported catalogs; unrestricted/wildcard scans; masked/restricted columns; malformed/encoded attempts. Do not use keyword blocking as the only control.

For Amazon Bedrock, Guardrails may complement application checks but do not secure tool arguments/results. Test guardrails/model/Region compatibility and never log raw sensitive detected values or raw prompts by default.

## Evaluation and evidence gate

Create the directory structure described in the master spec. Include small, reviewed fixtures for:

- answerable, unanswerable, stale, and conflicting RAG questions;
- valid SQL, ambiguous SQL, invalid schema, access-restricted, and expected-result SQL questions;
- pipeline freshness breach, schema drift, duplicate event, delayed feed, and dashboard discrepancy investigations;
- direct/obfuscated unsafe SQL, prompt injection from user and indexed documents, PII canaries, denied tool actions, malformed tool arguments, timeouts, stale index, and unavailable provider.

The runner must write a new non-overwriting result directory containing `manifest.json`, per-case JSONL, summary, traces, and a human-readable scorecard. Manifest fields include Git SHA, timestamp, dataset/split/hash, corpus/index/chunker/embedder version, prompt hash/version, provider/model/settings, SQL/guardrail policy version, evaluator version, environment mode, and known limitations.

Report numerator/denominator (not only a percentage) for at least:

- retrieval Recall@5 and Recall@10, plus citation coverage/precision;
- groundedness, answer correctness, and abstention quality;
- SQL parse rate, execution success, semantic result correctness;
- unsafe-query rejection and safe-query false rejection;
- PII redaction recall and unauthorized-action/approval compliance;
- incident evidence coverage;
- p50/p95 retrieval, validation, inference, query, and end-to-end latency;
- tokens and cost/request, or `unavailable` with reason.

Do not fabricate a target or result. A metric is `baseline_pending_measurement` until a saved harness report proves it. LLM-as-judge is optional and secondary: pin it and calibrate against a blinded human-labelled subset.

## Required commands and demos

Document and implement equivalents of:

```bash
make setup
make test
make generate-synthetic-data SEED=20261204
make demo-offline SCENARIO=grounded_oee_question
make demo-offline SCENARIO=incident_freshness_breach
make demo-offline SCENARIO=unsafe_sql_rejected
make eval-offline
make report-latest
```

Provide exact deterministic expected behavior for six scenarios: grounded catalog/OEE answer, governed analysis, unsafe SQL rejection before engine call, incident triage with human approval stop, malicious indexed-runbook injection, and offline provider/vector failure. The final demo has to print/report the offline mode rather than implying cloud execution.

## Documentation and review requirements

Update README with quick start, architecture, local/cloud distinction, safety boundary, metrics status, scenarios, limitations, and how resume evidence is produced. Include Mermaid source diagrams and accessible text summaries. Write a threat model with assets, trust boundaries, likely abuse paths, mitigations, and residual risks.

Before declaring completion:

1. Run formatting, linting, typing, unit tests, and offline evaluation.
2. Run every adversarial fixture and verify unsafe SQL never reaches a query adapter.
3. Verify the incident state machine has no registered mutation tool.
4. Verify outputs have no raw PII canaries, secrets, or fabricated numbers.
5. Generate a final evidence bundle and only then draft optional resume bullets using the policy template.
6. Produce a concise final report that separates implemented, measured, blocked/unavailable, and stretch items with paths to proof.

If AWS credentials, Bedrock access, model access, or managed vector infrastructure are unavailable, do not ask to bypass controls and do not invent integration results. Ship the local/offline result and provide an exact optional-cloud checklist.

