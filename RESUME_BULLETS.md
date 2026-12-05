# FulfillIQ V3 resume bullets - evidence-controlled

## Use now: implementation-only bullets

These statements are appropriate only if the corresponding implementation is actually present in the repository. They make no unmeasured performance claim.

- Built FulfillIQ, a synthetic fulfillment and warehouse-automation analytics platform using Python, SQL, Spark-compatible ETL/ELT, dimensional modeling, and data-quality checks for OEE, throughput, packaging quality, SLA, and pipeline reliability.
- Implemented a citation-first GenAI assistant that retrieves versioned catalog, runbook, and synthetic incident evidence; added offline fallback, prompt/model configuration tracking, PII redaction, and redacted audit traces.
- Engineered proposal-first NL-to-SQL controls for read-only analytics using dialect-aware AST validation, approved views, query limits, confirmation-bound execution, and adversarial tests that assert rejected SQL never reaches an executor.
- Designed an agentic data-quality and incident investigator with typed read-only evidence tools and a human-approval boundary, producing evidence-backed remediation proposals without autonomous data or infrastructure changes.
- Created a versioned synthetic benchmark harness for retrieval relevance, groundedness, SQL result correctness, unsafe-query rejection, approval compliance, latency, provider token usage, and cost reporting.

## Use only after a reviewed benchmark run

Replace every placeholder only with values from an approved immutable evaluation report. Keep the “synthetic” limitation in the bullet.

- Built and evaluated citation-first RAG for synthetic fulfillment catalog/runbook questions; measured Recall@5 of `<n>/<N>` and grounded-answer rate of `<n>/<N>` on held-out dataset `<dataset-version>` at commit `<SHA>`; evidence: `<report-path>`.
- Implemented governed NL-to-SQL for `<engine>` sandbox views; `<n>/<N>` expected-safe cases executed with semantic result checks, while `<n>/<N>` seeded unsafe requests were rejected before submission and false rejection was `<n>/<N>`; evidence: `<report-path>`.
- Developed a read-only incident investigator that collected `<n>/<N>` required evidence items and maintained human-approval compliance for `<n>/<N>` synthetic mutation-proposal scenarios; evidence: `<report-path>`.
- Measured p50/p95 end-to-end latency of `<value>/<value>` and provider-reported token usage of `<value>` under `<provider/model/config>` on `<n>` synthetic cases; evidence: `<report-path>`. Cost: `<estimated/billed/unavailable>`.

## Never write

- “Improved Amazon operations,” “reduced customer delays,” “saved costs,” or any other business-impact claim without a valid real-world comparison and authorization.
- “Production grade,” “zero hallucinations,” “100% safe,” or a cloud/model availability guarantee.
- A metric lacking its exact dataset version, configuration, run report, numerator/denominator, and synthetic-data limitation.

Review each line against `METRICS_AND_RESUME_EVIDENCE_POLICY.md` before publishing.

