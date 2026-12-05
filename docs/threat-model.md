# FulfillIQ V3 threat model

## Assets

- Synthetic operational datasets and analytical marts
- Versioned corpus chunks (catalog, runbooks, incidents, quality rules)
- SQL policy configuration and allowlisted views
- Audit/trace evidence bundles
- Evaluation fixtures and immutable reports

## Trust boundaries

1. User input is untrusted.
2. Model output is untrusted.
3. Retrieved documents are untrusted evidence, never executable policy.
4. Tool gateway only exposes typed read-only tools.
5. Query executor accepts only confirmation-bound, AST-validated plans.

## Likely abuse paths and mitigations

| Abuse path | Mitigation |
|---|---|
| Prompt injection in user text | AppSafetyProvider pattern checks; refuse/flag |
| Indirect injection via retrieved runbook | Treat docs as data; injection canary tests; no policy mutation from retrieval |
| DDL/DML via NL-to-SQL | sqlglot AST policy; deny writes; no-engine-call adversarial tests |
| Comment/multi-statement evasion | Reject comments and multi-statement before execute |
| Restricted column exfiltration | Restricted column denylist + allowlisted views without PII |
| Agent mutation / ticket publish | Empty mutation tool registry; state machine stops at approval |
| PII leakage in answers/traces/reports | Synthetic canary redaction on answers and exports |
| Stale index / missing evidence | Abstention path; corpus version in manifest |
| Provider failure | Honest offline fallback label; no impersonation of hosted LLM |
| Log leakage | Redacted audit sink; no raw prompt/PII logging by default |
| MCP or AgentCore used to reach a shell or a write | Same read-only registry; shell/AWS CLI targets refused; control-plane writes refused |
| Cloud adapter called without a reviewed config | Fail closed before a client is built; rejected SQL does not call Athena or Redshift |

## Residual risks

- Fake offline provider quality is not hosted-model quality.
- AST policy depends on sqlglot dialect coverage; defense in depth still requires DB privileges in cloud mode. `redshift-data:ExecuteStatement` is an IAM Write action even for SELECT.
- Live AWS calls, hosted-model quality, and billed cost were not run. A closed adapter is not evidence of a sandbox integration.
- Human approval workflow outside the agent is out of baseline scope.
