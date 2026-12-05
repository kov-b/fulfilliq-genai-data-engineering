# FulfillIQ V3 execution guide

## Goal

Build a recruiter-reviewable, local-first portfolio repository that proves data-engineering craftsmanship and bounded GenAI behavior on synthetic fulfillment data. The required outcome is a reproducible evidence bundle, not a claim of production impact.

## Phase 0 - project contract and threat model

**Build:** repository skeleton; data classification; synthetic-data notice; threat model; ADRs for provider, vector layer, SQL policy, and offline fallback.

**Decide before code:** supported local environment; approved analytic views; default model/provider behavior; whether cloud tests are permitted; no-write policy; evidence retention/redaction rules.

**Exit gate:** `AGENTS.md` is accepted; mutation-capable tool registry is empty; risk table includes prompt injection, PII, over-broad SQL, unsafe tool call, stale index, model failure, and log leakage.

## Phase 1 - data foundation

**Build:** deterministic generator using a fixed seed; raw Parquet events; Spark-compatible/Python transformations; star schema; data-quality checks; synthetic incident fault injection.

**Core tables:** machine events, fulfillment flow, packaging quality, returns, pipeline runs; facility, line, machine, product, and calendar dimensions.

**Quality checks:** schema contract, uniqueness/deduplication, referential integrity, null/range rules, partition freshness, volume drift, and PII-canary scan. Store the outcome as a queryable quality-result record.

**Exit gate:** two runs using the same seed have matching hashes; injected duplicate/late/schema-drift events trip intended checks; model data has documented grains and metric definitions.

## Phase 2 - analytics serving and controls

**Local build:** DuckDB/Parquet analytical views for OEE, throughput, defect, SLA, and pipeline-reliability metrics.

**Optional cloud adapter:** S3/Glue/Athena and Redshift serving marts. An Athena adapter uses a constrained workgroup. A Redshift adapter uses Data API plus a separate read-only database principal limited to allowlisted de-identified views. EMR/Spark and Hadoop/Hive are a documented scale/compatibility path.

**Exit gate:** query contracts return known fixture results; roles/views/policies prohibit writes; cost/time/row limits are configuration and tested.

## Phase 3 - citation-first RAG

**Build:** sanitized catalog entries, metric definitions, runbooks, quality rules, and synthetic incident history; document versions/hashes; chunker; embedding interface; metadata filters; vector/lexical retrieval; cited answer and abstention response schemas.

**Primary path:** OpenSearch Serverless vector search in an optional managed environment or pgvector. **Local path:** lexical or deterministic fake embedding retrieval. A Bedrock Knowledge Base can be evaluated only as a stretch implementation behind the same test contract.

**Exit gate:** each answer shows source IDs; an unanswerable case abstains; a stale/conflicting case discloses limitation; injection text is not followed.

## Phase 4 - model provider, prompts, and privacy

**Build:** provider/embedding/safety interfaces; Amazon Bedrock Runtime `Converse` adapter; fake deterministic provider; configuration-driven model/inference profile; immutable prompt/tool-schema/policy versions; input/output redaction and structured audit events.

**Guardrail posture:** optionally add Amazon Bedrock Guardrails after checking model/Region capability. It supplements application PII/redaction and tool validation; it cannot secure tool arguments/results itself.

**Exit gate:** cloud provider is optional and access-checked; offline fallback does not claim to be a model; trace has model/prompt/config IDs and has no raw canaries.

## Phase 5 - governed natural-language-to-SQL

**Build sequence:**

1. Retrieve authorized schema/metric context.
2. Generate a structured `SqlPlan`, not an immediate executable call.
3. Parse SQL with a dialect-aware AST parser.
4. Enforce one allowed statement, object/column/function allowlists, `LIMIT`, time/date/join/output/scan limits, and no comments/evasion.
5. Display canonical SQL, rationale, policy decision, estimate, and query fingerprint.
6. Require an explicit confirmation that binds to the fingerprint and config.
7. Execute under a read-only adapter; return a bounded result and trace.

**Exit gate:** safe fixture cases work; invalid/ambiguous cases ask/decline appropriately; all adversarial write/exfiltration cases show `engine_submission=false`.

## Phase 6 - agentic investigation, deliberately bounded

**Build:** deterministic state machine, typed read-only evidence tools, hypothesis/risk response schema, remediation proposal, approval-request artifact, trace events.

**Permitted tools:** retrieve runbook/incident/corpus, catalog lookup, quality results, pipeline run, and validated read-only query. **Forbidden:** rerun, backfill, repair, delete, grant, change configuration, and publish ticket.

**Exit gate:** the agent reaches `PENDING_HUMAN_APPROVAL` for a remediation proposal; code inspection and tests confirm no mutation route exists.

## Phase 7 - evaluation and adversarial testing

**Build:** development/validation/holdout/adversarial splits; frozen corpus/index metadata; per-case runner; run manifest; scorecard exporter; reviewer annotation workflow.

**Measure:** retrieval Recall@5/@10, citation coverage/precision, groundedness, answer correctness, abstention; SQL parse/execution/result correctness, unsafe rejection, safe false-rejection; PII redaction; incident evidence coverage and approval compliance; p50/p95 spans; tokens and cost if available.

**Exit gate:** a new immutable report folder contains raw per-case results, redacted traces, manifest, summary, and scorecard. Reports show numerators/denominators and do not contain invented values.

## Phase 8 - demos, documentation, and resume evidence

Run and record six deterministic demos:

1. Grounded OEE/catalog answer with citations.
2. Governed analytic query: proposed, validated, confirmed, bounded result.
3. Unsafe `DELETE` or restricted-column query rejected before executor.
4. Freshness/schema/duplicate incident triage ends at human approval.
5. Injected runbook text is flagged as untrusted, not obeyed.
6. Provider/index outage yields transparent evidence-only/unavailable fallback.

For every recorded demo, include command, seed, dataset/corpus hash, configuration, expected behavior, actual behavior, trace ID, and screenshot/report link. Create resume bullets only from the evidence policy template.

## Build schedule and decision gates

| Build increment | Primary focus | Gate to proceed |
|---|---|---|
| 1 | foundation and deterministic data | contracts + quality evidence |
| 2 | local analytics and policy skeleton | read-only fixture queries |
| 3 | RAG/local fallback | citations + abstention test |
| 4 | SQL safety | no-engine-call adversarial proof |
| 5 | investigation | no-mutation state-machine proof |
| 6 | harness | immutable scorecard evidence |
| 7 | AWS optional adapters | sandbox traces and cost caps |
| 8 | presentation | docs/demo/resume policy review |

Do not skip forward to an agent framework, MCP, a second provider, or polished UI when an earlier safety/evidence gate is not green.

## Final handoff checklist

- [ ] One-command local setup/test/evaluation path works without cloud credentials.
- [ ] All data and results are labelled synthetic.
- [ ] Architecture, trust boundary, data model, and limitations are documented.
- [ ] RAG citations, abstention, prompt injection, and PII redaction are tested.
- [ ] SQL validation and read-only identity are defense in depth; rejected SQL cannot submit.
- [ ] The agent cannot perform any state change and always stops at human approval.
- [ ] Cloud adapters and price/service assumptions are clearly optional and dated.
- [ ] Evidence bundle ties every reported score to configuration and data versions.
- [ ] Final resume lines have evidence review approval or remain implementation-only.

