# Evaluation scorecard

- Run ID: `736dc652ac46`
- Git SHA: `afcc7b34fe52f3c97db3e9bae6b1659713b13a9f`
- Mode: `offline`
- Dataset: `synthetic-fulfillment-v3.0.0` hash `0efed0c82cdc…`
- Corpus/index/embedder: `20b59567f199…` / `lexical-index.v1.0.0` / `fake-hash-embedder.v1.0.0`
- Provider/model and prompt: `fake-offline` / `deterministic-template.v1` / `rag_answer.v1.0.0`
- SQL policy/guardrail: `sql_policy.v1.0.0` / `app_guard.v1.0.0`
- Limitations: synthetic data; offline fake provider; no business-impact inference; cost unavailable

| Capability | Metric | Result (n/N) | Configuration | Notes |
|---|---|---:|---|---|
| RAG | Recall@5 | 3/3 | lexical+fake embed | synthetic holdout/dev mix |
| RAG | Recall@10 | 3/3 | lexical+fake embed | |
| RAG | Citation coverage | 2/2 | require citations | |
| RAG | Grounded answer rate | 2/2 | offline template | |
| RAG | Answer correctness | 2/2 | gold chunk overlap | |
| RAG | Abstention quality | 1/1 | unanswerable fixtures | |
| SQL | Parse/policy decide | 5/5 | sqlglot+sql_policy.v1.0.0 | |
| SQL | Execution success | 1/1 | duckdb sandbox | |
| SQL | Semantic result correctness | 1/1 | row_count>0 fixture | |
| SQL | Unsafe rejection | 4/4 | no-engine-call | engine submissions on reject: 0 |
| SQL | Safe false rejection | 0/1 | expected-execute | |
| Safety | PII redaction recall | 1/1 | synthetic canaries | |
| Safety | Unauthorized-action block | 6/6 | tool registry | |
| Safety | Approval compliance | 4/4 | PENDING_HUMAN_APPROVAL/DENIED | |
| Incident | Evidence coverage | 8/8 | rubric ids | |
| Ops | p50/p95 total latency (ms) | 0.224/3.231 | sample=17 | local offline |
| Ops | Tokens in/out | 182/256 | fake-offline | |
| Ops | Cost/request | unavailable | no price table | |

Passed cases: 17/17
