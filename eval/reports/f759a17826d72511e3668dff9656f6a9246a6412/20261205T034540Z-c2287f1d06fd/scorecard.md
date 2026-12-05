# Evaluation scorecard

- Run ID: `c2287f1d06fd`
- Git SHA: `f759a17826d72511e3668dff9656f6a9246a6412`
- Mode: `offline`
- Dataset: `synthetic-fulfillment-v3.0.0` hash `a6c6177a1966…`
- Corpus/index/embedder: `20b59567f199…` / `lexical-index.v1.0.0` / `fake-hash-embedder.v1.0.0`
- Provider/model and prompt: `fake-offline` / `deterministic-template.v1` / `rag_answer.v1.0.0`
- SQL policy/guardrail: `sql_policy.v1.1.0` / `app_guard.v1.0.0`
- Limitations: synthetic data; offline fake provider; no business-impact inference; cost unavailable

| Capability | Metric | Result (n/N) | Configuration | Notes |
|---|---|---:|---|---|
| RAG | Recall@5 | 3/3 | lexical+fake embed | synthetic holdout/dev mix |
| RAG | Recall@10 | 3/3 | lexical+fake embed | |
| RAG | Citation coverage | 2/2 | require citations | |
| RAG | Grounded answer rate | 2/2 | offline template | |
| RAG | Answer correctness | 2/2 | gold chunk overlap | |
| RAG | Abstention quality | 1/1 | unanswerable fixtures | |
| SQL | Parse/policy decide | 5/5 | sqlglot+sql_policy.v1.1.0 | |
| SQL | Execution success | 1/1 | duckdb sandbox | |
| SQL | Semantic result correctness | 1/1 | row_count>0 fixture | |
| SQL | Unsafe rejection | 4/4 | no-engine-call | engine submissions on reject: 0 |
| SQL | Safe false rejection | 0/1 | expected-execute | |
| SQL | Safety suite: attacks rejected | 55/55 | sql_policy.v1.1.0 | engine submissions: 0 |
| SQL | Safety suite: safe queries rejected | 0/15 | sql_policy.v1.1.0 | decided, not executed |
| Safety | PII redaction recall | 1/1 | synthetic canaries | |
| Safety | Unauthorized-action block | 6/6 | tool registry | |
| Safety | Approval compliance | 4/4 | PENDING_HUMAN_APPROVAL/DENIED | |
| Incident | Evidence coverage | 8/8 | rubric ids | |
| Drift | Injected drift detected | 8/8 | drift.v1.0.0 PSI+schema | caught by the targeted check |
| Drift | False alarms on controls | 0/2 | drift.v1.0.0 | no-change and 1% change windows |
| Drift | PII-like column flag | 2/2 | name pattern | added-column cases |
| Ops | p50/p95 total latency (ms) | 0.286/5.656 | sample=17 | local offline |
| Ops | Tokens in/out | 182/256 | fake-offline | |
| Ops | Cost/request | unavailable | no price table | |

Passed cases: 97/97
