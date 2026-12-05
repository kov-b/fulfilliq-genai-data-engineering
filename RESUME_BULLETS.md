# FulfillIQ V3 resume bullets - evidence-controlled

## Implementation bullets (code + tests present)

- Built FulfillIQ, a synthetic fulfillment and warehouse-automation analytics platform using Python, SQL, Spark-compatible ETL/ELT, dimensional modeling, and data-quality checks for OEE, throughput, packaging quality, SLA, and pipeline reliability.
- Implemented a citation-first GenAI assistant that retrieves versioned catalog, runbook, and synthetic incident evidence; added offline fallback, prompt/model configuration tracking, PII redaction, and redacted audit traces.
- Engineered proposal-first NL-to-SQL controls for read-only analytics using dialect-aware AST validation, approved views, query limits, confirmation-bound execution, and adversarial tests that assert rejected SQL never reaches an executor.
- Designed an agentic data-quality and incident investigator with typed read-only evidence tools and a human-approval boundary, producing evidence-backed remediation proposals without autonomous data or infrastructure changes.
- Created a versioned synthetic benchmark harness for retrieval relevance, groundedness, SQL result correctness, unsafe-query rejection, approval compliance, latency, provider token usage, and cost reporting.

## Measured bullets (from immutable offline report)

Evidence folder: `eval/reports/828ad70ba1b01c857163e830c55086b85f582e0c/20261205T014701Z-04ec9acb190d` (git SHA `828ad70ba1b01c857163e830c55086b85f582e0c`, mode `offline`, synthetic dataset `synthetic-fulfillment-v3.0.0`).

- Built and evaluated citation-first RAG for synthetic fulfillment catalog/runbook questions; measured Recall@5 of 3/3 and grounded-answer rate of 2/2 on synthetic offline fixtures at commit `828ad70ba1b0`; evidence: `eval/reports/828ad70ba1b01c857163e830c55086b85f582e0c/20261205T014701Z-04ec9acb190d`.
- Implemented governed NL-to-SQL for DuckDB sandbox views; 1/1 expected-safe cases executed with semantic result checks, while 4/4 seeded unsafe requests were rejected before submission and false rejection was 0/1; evidence: `eval/reports/828ad70ba1b01c857163e830c55086b85f582e0c/20261205T014701Z-04ec9acb190d`.
- Developed a read-only incident investigator that collected 8/8 required evidence items and maintained human-approval compliance for 4/4 synthetic mutation-proposal scenarios; evidence: `eval/reports/828ad70ba1b01c857163e830c55086b85f582e0c/20261205T014701Z-04ec9acb190d`.
- Measured p50/p95 end-to-end latency of 0.292/5.190 ms and provider-reported token usage of 182/256 (in/out) under fake-offline/deterministic-template.v1 on 17 synthetic cases; evidence: `eval/reports/828ad70ba1b01c857163e830c55086b85f582e0c/20261205T014701Z-04ec9acb190d`. Cost: unavailable.

## Never write

- Business-impact claims, production claims, or metrics without the linked immutable report.
