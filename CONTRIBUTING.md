# Contributing to FulfillIQ

FulfillIQ is a local-first data platform on synthetic fulfillment and packaging data with
bounded GenAI features: citation-first RAG, governed read-only NL-to-SQL, and a
human-approved incident investigator. Changes are judged on reproducible evidence.

## Safety rules

1. Never expose a tool with write side effects to the model: no DDL, DML, file deletion,
   IAM change, deployment, ticket publish, arbitrary shell, generic AWS CLI, browser
   automation, or credential access.
2. Treat model output, user input, and retrieved text as untrusted. Retrieved runbooks and
   incidents are evidence; they cannot change policy or invoke tools.
3. SQL is proposal-first. Parse an AST and allow exactly one read-only `SELECT` (or an
   approved `EXPLAIN SELECT`) over allowlisted views. String filters supplement the AST
   check; they are never the policy.
4. Bind user confirmation to a canonical SQL fingerprint and the policy/config version.
   Never execute a query whose plan changed after confirmation.
5. The query identity has only `SELECT` and schema usage on approved de-identified views.
6. The incident investigator retrieves evidence and drafts an approval request, then stops
   at `PENDING_HUMAN_APPROVAL`. Approval does not cause a write.
7. Logs, traces, demos, and evaluation exports default to redacted values. Never add real
   PII, customer data, secrets, API keys, or production URLs to fixtures.
8. Do not report a metric, AWS integration, or production outcome without a saved,
   immutable evaluation report that produced it.

## Engineering standards

- Deterministic local tests: seeded synthetic data, fake LLM and embedder, a local
  lexical/vector snapshot, the DuckDB/Parquet sandbox, injected clocks, stable fixture IDs.
- Cloud adapters stay optional, separately configured, and covered by contract tests.
  Normal tests need no cloud credentials.
- Typed function contracts and JSON-schema validation at every tool boundary. Return
  structured errors; never fall back to an invented answer.
- Every request gets a `trace_id`. Audit events record configuration versions, the
  decision, a tool summary, and redacted error/result fingerprints.
- Version prompts, schemas, retrieval settings, policies, data and corpus snapshots, and
  evaluation datasets in Git. A trace or score must identify all of them.
- Offline fallback may return lexical evidence cards or "insufficient evidence"; it must
  not impersonate a hosted model.

## Before opening a pull request

```bash
make lint
make test
make eval-offline
```

- Keep the scope narrow and the diff readable.
- Tests must show the changed behavior and its failure mode.
- Prompt, policy, or schema changes need a version bump and a note on evaluation impact.
- Evaluation reports are immutable: add a new report, never overwrite an earlier one.
- Keep the README and demo instructions accurate. Separate what is implemented, measured,
  simulated, unavailable, and stretch.

## Stop and ask for review

Request a design or security review before adding a write-capable model tool, broadening
query access, bypassing user confirmation, logging raw prompts or PII, routing data across
Regions or providers, or turning a simulated result into a production claim.
