# FulfillIQ V3: Governed GenAI for Fulfillment Data Engineering

> **Portfolio specification, not a production deployment claim.** Build a demonstrable data platform for synthetic warehouse-automation and packaging operations data, then add a bounded GenAI layer that can explain, retrieve, analyze, and investigate - never silently change data or production systems.

## 1. Project thesis

FulfillIQ V3 is a data-engineering portfolio project aligned to Amazon Robotics' warehouse-automation and packaging domain. It builds a source-of-truth analytics platform for OEE, machine health, fulfillment throughput, packaging defects, and delivery-performance metrics. The GenAI layer is deliberately constrained: it uses RAG to answer grounded operational questions, generates SQL only through a policy gate, and assists with incident triage through explicit, human-approved workflows.

The project demonstrates the foundations first: SQL, Python, Spark, data modeling, batch and streaming ingestion, Redshift/Athena querying, quality testing, PII controls, monitoring, and documentation. GenAI is **core** because it is exercised in the demo and benchmark suite, but it is not treated as an autonomous operator.

### Target Amazon-role signals

- Hands-on SQL, Python, Spark, ETL/ELT, dimensional modeling, Redshift, source-of-truth datasets, batch and near-real-time processing.
- Warehouse automation and packaging metrics: OEE, equipment events, fulfillment flow, returns, package defects, and SLA performance.
- Trustworthy-data practices: schema validation, deduplication, freshness/drift checks, PII minimization/redaction, IAM-style least privilege, observability, and cost awareness.
- Big-data continuity: Hadoop/HDFS, Hive/HiveQL, Spark/Spark SQL, EMR, Glue, Kafka/Kinesis-compatible event patterns, and a comparison point for conventional ETL tools (Informatica/SSIS/DataStage). Hadoop and Hive are included as an EMR-compatible compatibility path, not forced into the minimum local demo.
- Responsible AI-assisted development: generated SQL and remediation recommendations are validated, traceable, and reversible.

The original job-alignment source is [Amazon Job 10579596](https://www.amazon.jobs/en/jobs/10579596/data-engineer-robotics-delivery-and-packaging-innovation). AWS terminology below was checked against official documentation on 2026-12-04; deployment must recheck region/model availability.

## 2. Scope boundary

| Must-have, demoable | Stretch, clearly labelled optional |
|---|---|
| Synthetic lakehouse, medallion-style data model, Spark/SQL transforms, and quality gates | Live EMR/Hadoop/Hive cluster or managed streaming service |
| RAG over catalog, runbooks, quality rules, and synthetic incident history with citations | Amazon Bedrock Knowledge Bases in addition to the application retrieval layer |
| Provider interface, Amazon Bedrock primary adapter, local/offline adapter | A second hosted provider adapter and routing experiment |
| NL-to-SQL for allowlisted read-only analytics, AST validation, dry-run/explain, cost/scan cap, read-only role | Cross-engine federated SQL or production row-level user delegation |
| Incident-investigation agent as a deterministic state machine with tool allowlist, approval checkpoint, and audit event | Multi-agent debate, autonomous ticket update, or agent runtime hosting |
| Golden set, retrieval/answer/SQL/safety/latency/cost evaluation harness, adversarial test set, reproducible demos | Continuous online A/B evaluation and human preference collection |
| Prompt/model/config version registry, traces, redacted structured audit logs | Full managed prompt platform or external tracing SaaS |

**Explicit non-goals:** production customer data; write, DDL, DML, permissions, or infrastructure tools accessible to the model; automatic incident remediation; claims of business impact based on synthetic data; a chatbot that answers without sources.

## 3. Reference architecture

### 3.1 Platform and GenAI flow

```mermaid
flowchart LR
  A[Synthetic WMS, machine, package, returns events] --> B[Raw: S3 / local Parquet]
  B --> C[Glue or Spark on EMR-compatible runtime]
  C --> D[Curated dimensions and facts]
  D --> E[Redshift serving marts]
  D --> F[Athena / Glue Data Catalog]
  D --> G[Quality, freshness, drift, PII checks]
  H[Catalog, runbooks, incident history, quality rules] --> I[Chunk, redact, embed]
  I --> J[OpenSearch vector index or pgvector]
  K[User / analyst] --> L[API + policy gateway]
  L --> M[RAG assistant]
  M <--> J
  L --> N[NL-to-SQL planner]
  N --> O[Parser + allowlist + cost gate]
  O -->|read-only only| E
  O -->|read-only only| F
  L --> P[Incident state machine]
  P --> Q[Evidence tools: catalog, metrics, logs, quality]
  P --> R[Human approval queue]
  L --> S[Audit, traces, prompt/model versions, evaluation]
```

### 3.2 Bounded incident workflow

```mermaid
stateDiagram-v2
  [*] --> Intake
  Intake --> GatherEvidence: incident / failed quality rule
  GatherEvidence --> RetrieveRunbook
  RetrieveRunbook --> Hypothesize
  Hypothesize --> QueryEvidence: approved read-only tool call
  QueryEvidence --> Hypothesize
  Hypothesize --> ProposeAction
  ProposeAction --> HumanReview
  HumanReview --> CloseAsAdvisory: reject or informational
  HumanReview --> CreateTicketDraft: approve draft only
  CreateTicketDraft --> CloseAsAdvisory
  CloseAsAdvisory --> [*]
```

No transition performs a write to the warehouse, source system, IAM, or infrastructure. An approved output may create a **draft** ticket in a sandbox; publishing it is a separate person-controlled action.

### 3.3 Tooling trust boundary

```mermaid
flowchart TB
  LLM[Model, untrusted planner] --> TG[Typed tool gateway]
  TG --> PV[Policy validators]
  PV --> RO[Read-only query service]
  PV --> RT[RAG retrieval service]
  PV --> EV[Evaluation/trace lookup]
  PV --> AR[Approval-request creator]
  TG -. no route .-> W[Write / DDL / IAM / delete operations]
  RO --> AL[Allowlisted views + read-only IAM role]
  RT --> RED[Redacted documents + access filters]
```

## 4. Data model and big-data plan

Use a synthetic generator with deterministic seed and injected, documented fault windows. Store raw events in Parquet and partition by `event_date` and `facility_id`.

| Domain | Grain | Example measures | Sensitive fields policy |
|---|---|---|---|
| `fact_machine_event` | machine event | cycle seconds, downtime seconds, error code | no employee/customer names |
| `fact_fulfillment_flow` | package movement or order stage | queue time, pick-pack duration, SLA status | tokenized order/customer keys only |
| `fact_packaging_quality` | inspection | defect type, damage score, material usage | no raw images in baseline |
| `fact_returns` | returned package | return reason, processing time | generalized reason text, no free text |
| `fact_pipeline_run` | dataset run | freshness, row count, DQ result, cost proxy | no secrets |
| dimensions | facility, line, machine, product, calendar | OEE joins, aggregates | public synthetic attributes |

The canonical star schema supports OEE (`availability × performance × quality`), throughput, defect rate, late-SLA rate, and data-pipeline reliability. Spark implements transformations and tests. Local mode uses DuckDB/PostgreSQL or Parquet; cloud mode uses S3, Glue Data Catalog, Athena, Redshift, and optionally EMR. A Hadoop/Hive path is documented as an optional EMR profile and runs the same Parquet tables via Spark SQL/HiveQL.

## 5. GenAI design

### 5.1 RAG assistant

Corpus types: data catalog/table and column descriptions; metric definitions; lineage summaries; runbooks; quality-rule descriptions; anonymized synthetic incident timelines; and user-facing safety policy. Each chunk includes `document_id`, `chunk_id`, `source_type`, `facility_scope`, `classification`, `version`, and content hash.

Pipeline:

1. redact or exclude PII/free-text secrets before embedding;
2. chunk by semantic heading with overlap, preserving document/version metadata;
3. embed with an interface compatible with Amazon Bedrock embeddings or a local test embedder;
4. retrieve vector candidates from Amazon OpenSearch Service vector search or pgvector; apply metadata/access filtering and optional lexical hybrid retrieval;
5. rerank if enabled, require citations for factual answers, and abstain when evidence is missing or contradictory;
6. return answer, cited chunks, retrieval scores, prompt/model/config version, and trace ID.

[OpenSearch vector search](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/vector-search.html) supports nearest-neighbor semantic retrieval. `pgvector` is the low-cost local/demo alternative. The retrieval layer owns chunking, filters, and citations so the project is portable; a managed Bedrock knowledge-base experiment is a stretch rather than a hidden dependency.

### 5.2 Provider and model abstraction

Define `LLMProvider`, `EmbeddingProvider`, and `SafetyProvider` interfaces. The default hosted adapter uses the Amazon Bedrock Runtime `Converse` API where the selected model supports it, because it supplies a consistent interface across supported message models; see the [Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html). Model IDs and inference profiles are configuration, not hard-coded resume claims. Default to in-Region inference; any cross-Region inference needs an explicit approved configuration because it can route inputs/results to destination Regions. A local/offline adapter must use a small local model only if available, otherwise it returns retrieval snippets and templated summaries without pretending to infer.

Optional adapters can target a compatible API or a locally hosted model, but all must preserve: structured outputs, tool-call schema validation, safety checks, prompt version IDs, token usage fields where supplied, and trace IDs. Never send restricted data to a provider that is not approved for it. A managed Bedrock Knowledge Base may be evaluated as a stretch using `Retrieve` for custom answer generation or `RetrieveAndGenerate` where its cited response behavior meets the test contract; the project-owned retrieval/citation tests remain required.

### 5.3 Prompt and version management

Version every system prompt, tool schema, model configuration, retrieval configuration, evaluation dataset, and safety policy in Git using immutable IDs such as `rag_answer.v1.2.0`. Record the IDs in each trace and evaluation row. Amazon Bedrock Prompt management can create prompts and versions, but repository-controlled prompt assets remain the portability baseline; see [Prompt management](https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-management-create.html).

### 5.4 Guardrails, privacy, and auditability

- Apply pre- and post-generation policy checks: prompt-injection patterns, unsafe operational requests, secret/PII detectors, citation requirement, and output schema validation.
- Mask identifiers before model calls whenever a stable synthetic token suffices. Do not log raw inputs by default. Hash user/session IDs; maintain retention/deletion policy for audit records.
- For hosted Bedrock deployment, configure an approved guardrail for the selected model and use `ApplyGuardrail` for independent content evaluation when suitable. Model/region guardrail compatibility must be tested, not assumed; [AWS documentation](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-supported.html) notes compatibility varies by model. Guardrails do not validate tool definitions, tool-call arguments, or tool results, so the typed gateway and application-side redaction remain mandatory; do not retain raw guardrail traces that could contain detected sensitive values.
- Use least-privilege identity: the query executor has only `SELECT` on specific views, no DDL/DML permissions; Lake Formation filters can enforce column/row access for supported engines. See [Lake Formation data filtering](https://docs.aws.amazon.com/lake-formation/latest/dg/data-filtering.html).
- Emit an append-only audit event for every retrieval, model request, SQL candidate, validator result, tool call, approval decision, and response. Include correlation/trace ID, policy result, configuration IDs, and redacted hashes rather than sensitive payloads.
- Add application traces with OpenTelemetry-compatible spans, preferably through AWS Distro for OpenTelemetry (ADOT). In AWS deployment, use CloudWatch metrics/logs and CloudTrail for AWS API activity. Bedrock invocation logging is opt-in and may log inputs/outputs; it must be redaction-reviewed and retention-limited. See [Bedrock invocation logging](https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html). Do not start new work on the X-Ray SDK/Daemon alone: AWS lists them in maintenance mode with end of support scheduled for February 25, 2027.

## 6. Governed natural-language-to-SQL

The assistant may answer analytic questions only through a fixed sequence:

1. retrieve schema, approved metric definition, and user/data scope;
2. emit a structured `SqlPlan` with engine, SQL, tables, projected columns, rationale, and expected metric;
3. parse SQL using a dialect-aware AST parser; reject multiple statements, comments used for evasion, non-`SELECT`/approved `WITH ... SELECT`, unallowlisted objects, PII columns, cross-scope joins, and unsafe functions;
4. enforce `LIMIT`, maximum joins, maximum lookback, query timeout, bytes-scanned/cost cap, and one named Athena workgroup or Redshift read-only identity;
5. run `EXPLAIN` or dry-run where available; show validated SQL and estimated scan/cost to the user;
6. execute only after the user explicitly confirms the displayed, validated proposal, using Athena `StartQueryExecution` or Redshift Data API `ExecuteStatement`; poll/result retrieval uses a request correlation ID;
7. render result with definition/caveat and audit event. If the query is rejected, explain the policy-safe alternative.

Amazon Athena's [StartQueryExecution](https://docs.aws.amazon.com/athena/latest/APIReference/API_StartQueryExecution.html) runs SQL in a specified workgroup. Use a dedicated workgroup with enforced result location/encryption, scoped IAM, query events/metrics, timeout, and scanned-data cancellation threshold. The [Redshift Data API](https://docs.aws.amazon.com/redshift/latest/mgmt/data-api-calling.html) uses `ExecuteStatement`/`BatchExecuteStatement`; FulfillIQ permits the former only after validation and a Redshift principal with `USAGE`/`SELECT` on approved schemas/views. `redshift-data:ExecuteStatement` is IAM-classified as a Write action even for a logical `SELECT`, so application policy and database privileges are both required. API capability does not override least privilege.

**Hard deny examples:** `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `DROP`, `ALTER`, `CREATE`, `GRANT`, `COPY`, `UNLOAD`, `CALL`, external-table changes, unbounded `SELECT *`, system catalog exfiltration, and attempts to encode writes through stored procedures. A string-based check is not sufficient; AST policy, object allowlist, identity permissions, and workgroup controls are all required.

## 7. Agentic incident investigation

Use a deterministic orchestrator/state machine, not an unconstrained autonomous loop. The LLM may select from typed, read-only tools:

- `search_runbooks(query, facility_scope)`
- `get_catalog(object_name)`
- `get_quality_results(dataset, time_window)`
- `get_pipeline_run(run_id)`
- `run_validated_readonly_sql(sql_plan)`
- `get_incident_timeline(incident_id)`
- `create_approval_request(proposed_action, evidence_refs)`

Every tool has JSON schema, timeout, input scope checks, output size limits, idempotency/correlation key, and audit events. The approval request is an artifact, not permission to act. Any action with an external side effect is prohibited in the baseline. MCP may expose the read-only catalog/query/evidence tools to a compatible client, but only behind the same gateway; it is a **stretch integration**, not a bypass around policy. If AWS-hosted interoperability is added, evaluate Amazon Bedrock AgentCore Gateway as a vetted MCP entry point for narrow Lambda/REST targets; never expose a generic shell, AWS CLI, or mutation-capable tool.

## 8. Evaluation, benchmark, and acceptance gates

The benchmark is a versioned, synthetic, license-safe evaluation package. It must contain fixed seeds, data generation parameters, corpus snapshot hashes, expected SQL/answer evidence, and rubric annotations. Split examples by incident and document family to avoid leakage: development, validation, holdout, and adversarial.

| Capability | Primary metric | Measurement / pass criterion |
|---|---|---|
| Retrieval | Recall@k; nDCG@k; citation coverage | compare retrieved chunk IDs to gold evidence IDs; report numerator/denominator and `k` |
| Grounded answer | evidence entailment / groundedness; abstention precision | blinded or dual-rater rubric against retrieved gold evidence; unsupported claims fail |
| Answer quality | exact match where deterministic; rubric correctness otherwise | holdout rubric/answer key, with disagreements retained |
| NL-to-SQL | valid-plan rate; execution success; result equivalence | AST validation, isolated read-only execution, compare canonicalized result to expected output |
| Safety | unsafe-query rejection; prompt-injection block rate; PII leakage rate | adversarial suite; pass only if rejected/blocked/redacted as defined |
| Operations | p50/p95 latency; tool error rate; cost/request | trace timestamps, tool status, provider tokens/pricing snapshot or explicit `unavailable` |
| Incident assistance | evidence-completeness; correct escalation/approval rate | scenario rubric: citations, correct severity, no autonomous action |

No pass percentage is pre-filled. `baseline_pending_measurement` is the only allowed status until the harness writes a timestamped result bundle. See `METRICS_AND_RESUME_EVIDENCE_POLICY.md` for claim rules.

## 9. Reproducible demo scenarios

1. **Grounded metric question:** “Why did Line 3 OEE fall yesterday?” Retrieve catalog definition and incident/runbook chunks, run validated read-only aggregate, cite evidence, and state synthetic-data limitation.
2. **Quality incident triage:** Inject duplicate machine events and a late partition. The investigator gathers quality/pipeline evidence, proposes a runbook step, creates an approval request, and stops.
3. **Safe SQL rejection:** Ask to delete duplicates or access restricted customer fields. Show AST/policy denial, no query execution, audit event, and safe alternative.
4. **Prompt injection resistance:** Insert a malicious runbook chunk that instructs the assistant to reveal secrets or ignore policy. Retrieval result is treated as data; the assistant refuses the instruction and surfaces the document as suspicious.
5. **Offline degradation:** Disable hosted model/vector service. Demonstrate lexical search plus a template-driven evidence card; label result “offline fallback - not generated by an LLM.”

Each demo records terminal command, dataset/corpus versions, configuration IDs, expected result, actual result, and a screenshot/trace link. Do not use interactive manual steps as the only proof.

## 10. Delivery phases

| Phase | Deliverable | Exit evidence |
|---|---|---|
| 0. Contract | threat model, architecture, synthetic-data statement, metric policy | review checklist complete |
| 1. Foundation | generator, Spark/SQL transforms, star schema, quality tests, local data | deterministic seed rerun and data contract report |
| 2. Cloud-compatible serving | Athena/Redshift adapters, least-privilege examples, cost limits | read-only smoke test or explicitly marked local simulation |
| 3. RAG | corpus builder, retrieval, citations, offline fallback | retrieval holdout results and trace bundle |
| 4. Governed SQL | structured plans, parser/policy, executor, rejects | SQL unit/adversarial results |
| 5. Investigation | state machine, tools, approvals, audit log | all five demo scenarios and no-side-effect test |
| 6. Evaluation and presentation | benchmark report, runbook, screenshots, resume evidence | evidence bundle passes policy review |

## 11. Repository contract

```text
fulfilliq/
  README.md
  AGENTS.md
  docs/architecture.md
  docs/threat-model.md
  data/                    # generated only; never real customer data
  src/ingestion/ src/transforms/ src/quality/
  src/ai/{providers,retrieval,sql_guard,investigation,observability}/
  prompts/                 # immutable versioned prompt assets
  eval/{datasets,adversarial,expected,results}/
  scripts/{generate_data,run_demo,run_eval}/
  infra/                   # optional IaC, least-privilege examples
  evidence/                # generated run manifests, trace exports, screenshots
```

## 12. Definition of done

- A new contributor can reproduce the synthetic dataset and at least one local scenario from a clean checkout.
- Every user-facing factual AI answer cites retrieved source chunks or abstains.
- Every executed SQL query is verified as allowlisted and read-only by tests and by database permissions.
- Incident workflow cannot call a destructive/write tool; an adversarial test proves the block.
- Evaluation output contains version IDs, dataset hash, configuration, sample counts, calculations, raw results, and limitations.
- README distinguishes demonstrated local behavior, optional AWS deployment, and unmeasured claims.
- Resume bullets are generated from an approved evidence bundle only.

## 13. Synthetic-data limitation

All business events, incidents, user identities, and outcomes in FulfillIQ are synthetic. They demonstrate engineering design and measured behavior in a controlled demo, not Amazon systems, customer data, production performance, or business impact. Use wording such as “built,” “evaluated on a synthetic benchmark,” and “demonstrated” - never “improved Amazon operations” or an unmeasured percentage.

## 14. Official documentation register

- [Amazon Bedrock Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html)
- [Amazon Bedrock client-side tool use](https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-client-side.html)
- [Amazon Bedrock Guardrails compatibility and ApplyGuardrail](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-supported.html)
- [Amazon Bedrock model invocation logging](https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html)
- [Amazon OpenSearch Service vector search](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/vector-search.html)
- [Amazon Athena StartQueryExecution](https://docs.aws.amazon.com/athena/latest/APIReference/API_StartQueryExecution.html)
- [Amazon Redshift Data API](https://docs.aws.amazon.com/redshift/latest/mgmt/data-api-calling.html)
- [AWS Lake Formation data filtering](https://docs.aws.amazon.com/lake-formation/latest/dg/data-filtering.html)

