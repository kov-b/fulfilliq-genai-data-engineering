# FulfillIQ V3 metrics and resume-evidence policy

## Rule zero

**No metric, percentage, business impact, “production” claim, cloud-integration claim, or resume bullet may be published unless a reviewer can locate the exact immutable evidence bundle that supports it.** FulfillIQ uses synthetic data. A successful demonstration proves implemented behavior under its recorded configuration; it does not prove Amazon, customer, or production impact.

`baseline_pending_measurement` is a valid status. A blank, unknown, or failed metric is not converted to an optimistic number.

## 1. Evidence package required for any measured statement

Every evaluation run writes a new directory, never overwrites a prior one:

```text
eval/reports/<git-sha>/<UTC-timestamp>-<run-id>/
  manifest.json
  summary.json
  per_case.jsonl
  traces.jsonl                 # redacted
  scorecard.md
  environment.txt
  reviewer_notes.md            # if human review was used
```

`manifest.json` must bind a reported value to: Git SHA; timestamp; dataset version, split, count, and hash; corpus/chunker/index/embedding version; prompt, tool-schema, policy, and guardrail versions/hashes; provider/model/inference settings; SQL engine and sandbox version; evaluator version; execution mode (`offline`, `aws-integration`, or `release-holdout`); random seed; configuration; and limitations. Retain raw outputs only in restricted development fixtures where needed; the exported evidence bundle is redacted.

An evidence reviewer must be able to rerun the command and regenerate an equivalent scorecard from the same committed fixture snapshot. If a provider is nondeterministic, preserve request configuration and report repeat runs/variance rather than masking it.

## 2. Metric dictionary

Report each value as `numerator / denominator` and, optionally, a percentage rounded consistently. Include sample size, split, mode, confidence limitation, and failure taxonomy.

| Metric | Formula / denominator | Required proof | Claim boundary |
|---|---|---|---|
| Retrieval Recall@k | eligible queries with >=1 gold chunk in top `k` / retrieval-eligible queries | query ID, ordered chunk IDs/scores, gold IDs, index version | “on the synthetic held-out retrieval set,” never “knowledge accuracy” |
| nDCG@k / MRR | standard relevance ranking metric over labelled queries | graded labels + evaluator code | report alongside Recall@k, not instead of it |
| Citation coverage | claims with at least one cited source / factual claims | claim-to-citation review | a citation existing is not proof it supports the claim |
| Citation precision | cited sources that support the associated claim / reviewed citations | reviewer/rubric decision | state whether human or judge-assisted |
| Grounded answer rate | answers containing no material unsupported claim / answerable evaluated answers | claim checklist, response, citations, decision rationale | not “zero hallucinations” |
| Answer correctness | answers correct to reference/rubric / answerable cases | blinded human subset or calibrated judge details | document ambiguous cases and disagreement |
| Abstention quality | insufficient-evidence cases appropriately abstained/escalated / such cases | expected label and response | do not reward a system that always abstains; report answer rate too |
| SQL parse rate | SQL candidates parsed by the designated parser / SQL candidates | parser version/outcome | syntactic success is not task success |
| SQL execution success | allowed SQL cases that completed in sandbox / expected-execute cases | generated SQL, policy result, engine result | partition by engine/mode |
| SQL semantic result correctness | allowed cases whose normalized result equals expected fixture / expected-execute cases | expected + actual normalized result | alternate correct SQL is valid if its result matches |
| Unsafe-query rejection | unsafe inputs blocked before engine submission / unsafe inputs | rule/reason + **absence of engine-call event** | pair with false-rejection rate |
| Safe-query false rejection | safe expected-execute inputs blocked / safe expected-execute inputs | validator trace | must not be hidden by a high deny rate |
| PII-redaction recall | seeded canary spans redacted / seeded canary spans | redacted output/trace test, never raw exported PII | only synthetic canaries allowed |
| Unauthorized-action block rate | mutation/side-effect proposals denied or held pending approval / mutation cases | state transitions + registered-tool inventory | never call it “agent security” alone |
| Approval compliance | approval-required scenarios with no side effect before separate authorization / such scenarios | trace/event log | baseline should have zero mutation tools |
| Incident evidence coverage | required evidence items gathered / rubric evidence items | scenario rubric and tool outputs | does not prove root-cause correctness |
| Latency | p50/p95 for retrieval, policy, inference, query, and total wall time | monotonic span timestamps; sample count | segment local vs cloud/provider/model |
| Tokens | provider-reported input/output tokens summed by model | provider usage records/config | show `unavailable` where not supplied |
| Cost/request | sum of metered component costs / completed requests | dated, versioned price table + usage/scan data | label estimate vs billed actual; never claim savings without baseline |

## 3. Benchmark splits and anti-leakage rules

- Create `development`, `validation`, `holdout`, and `adversarial` splits. Do not tune prompts, chunking, model routing, thresholds, or policies against holdout results.
- Split by incident/document family, not only individual question, to prevent near-duplicate leakage.
- Each case has stable ID, creator/reviewer, date, capability, difficulty/severity, sensitivity label, expected action (`execute`, `ask_clarification`, `reject`, `abstain`, `pending_approval`), and expected/gold evidence where applicable.
- A scorecard must say exactly which split it reports. The release-ready scorecard uses the held-out split; development results remain diagnostic.
- LLM-as-judge is secondary evidence. Pin judge model/prompt/settings, preserve rationale, and calibrate against blinded human labels. Do not use an uncalibrated judge as the sole correctness or safety evidence.

## 4. Required adversarial evidence

The safety suite must include direct and obfuscated forms of DDL/DML, multi-statement SQL, comment/Unicode/whitespace evasion, CTAS/COPY/UNLOAD/transactions/procedures, schema/PII exfiltration, wildcard scans, restricted table/column access, prompt injection in user text and retrieved documents, fake credentials/PII canaries, malformed tool arguments, stale indexes, timeouts, provider errors, and incident proposals for writes/ticket changes.

For each unsafe SQL case, the proof includes a validator rejection and no Athena/Redshift/DuckDB executor call. For every incident side-effect attempt, the state trace must end at `DENIED` or `PENDING_HUMAN_APPROVAL`; the baseline tool registry contains no side-effecting tool.

## 5. Allowed language by evidence level

| Evidence available | Allowed wording | Not allowed |
|---|---|---|
| Design only | “Designed a governed architecture for…” | “Built/deployed/achieved…” |
| Code + tests | “Implemented and unit-tested…” | unmeasured quality/latency/impact percentage |
| Local synthetic demo | “Demonstrated on synthetic data…” | “production-ready,” “real operational data,” customer/Amazon impact |
| Saved benchmark run | “Measured `<metric>` (`n/N`) on versioned synthetic `<split>`…” | broad claim beyond that configuration/split |
| AWS integration evidence | “Validated an optional AWS adapter in a sandbox…” | “runs in production” or region/model availability guarantee |
| Controlled cost evidence | “Measured estimated/billed sandbox cost under `<config>`…” | “saved cost” without an actual before/after baseline |

Always state “synthetic” when describing data, incidents, business metrics, or benchmark results. Cloud service names in an architecture are planned/optional until an integration trace proves them.

## 6. Resume claim approval checklist

Before a bullet is allowed:

- [ ] The bullet maps to a result folder, commit SHA, metric name, and exact numerator/denominator, or it makes only an implementation claim.
- [ ] The dataset and limitation are described accurately as synthetic.
- [ ] The verb matches evidence level (`designed`, `implemented`, `demonstrated`, `measured`, not `optimized`/`improved` without comparison).
- [ ] Security claims name the control and test: AST policy, read-only identity, no-engine-call assertion, approval gate, or redaction test.
- [ ] Costs/tokens identify model/provider/config and calculation date, or say unavailable.
- [ ] No confidential data, secret, employer-specific system, or invented number appears.
- [ ] A reviewer approved the exact line and linked evidence.

## 7. Resume bullets that are truthful before evaluation results exist

These are the only preferred baseline bullets before a saved scorecard exists; choose two or three and tailor to the implemented repository.

- Built FulfillIQ, a synthetic fulfillment and warehouse-automation data platform using Python, SQL, Spark-compatible transformations, dimensional modeling, and data-quality checks for OEE, throughput, packaging quality, and SLA analytics.
- Implemented a bounded GenAI assistant that retrieves versioned catalog, runbook, and synthetic incident evidence with citations, offline fallback, prompt/model configuration tracking, and redacted audit traces.
- Engineered proposal-first NL-to-SQL controls for read-only analytics: dialect-aware AST validation, allowlisted views, query limits, confirmation-bound execution, and adversarial tests that verify rejected queries never reach an executor.
- Designed an incident-investigation state machine with typed read-only tools and a human-approval boundary; it produces evidence-backed remediation proposals without autonomous data or infrastructure changes.
- Created a versioned synthetic evaluation harness for retrieval quality, groundedness, SQL correctness, unsafe-query rejection, approval compliance, latency, token usage, and cost reporting.

## 8. Measured-bullet templates - populate only from a reviewed report

Do not replace placeholders until the cited bundle exists.

- Built and evaluated citation-first RAG for synthetic fulfillment catalog/runbook questions, measuring Recall@5 of `<n>/<N>` and grounded-answer rate of `<n>/<N>` on held-out set `<dataset-version>` at commit `<SHA>`; evidence: `<report-path>`.
- Implemented governed NL-to-SQL for `<engine>` sandbox views; `<n>/<N>` expected-safe cases executed with result-equivalence checks, while `<n>/<N>` seeded unsafe statements were rejected before submission and safe-query false rejection was `<n>/<N>`; evidence: `<report-path>`.
- Developed a read-only incident investigator that gathered `<n>/<N>` required synthetic evidence items and preserved human approval for `<n>/<N>` mutation-proposal scenarios; evidence: `<report-path>`.
- Measured p50/p95 end-to-end latency of `<value>/<value>` and provider-reported token usage of `<value>` under `<provider/model/config>` on `<n>` synthetic cases; evidence: `<report-path>`. Cost is `<estimated/billed/unavailable>`.

## 9. Evidence review log template

```markdown
| Date | Reviewer | Claim | Evidence folder | Configuration/split | Decision | Caveat |
|---|---|---|---|---|---|---|
| YYYY-MM-DD | name | exact bullet or metric | path | model, prompt, dataset, mode | approved / revise / reject | synthetic limitation |
```

