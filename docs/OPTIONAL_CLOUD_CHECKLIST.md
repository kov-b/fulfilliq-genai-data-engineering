# Optional cloud checklist

Offline tests and demos do not use this checklist. Do not mark hosted quality, billed cost, or live cloud behavior as measured unless a sandbox run records them.

## Gates that must all be true before any network call

1. `aws.enabled: true`
2. `aws.allow_network: true`
3. `aws.region` set to the in-Region destination
4. Cross-Region inference left false, or `aws.cross_region_reviewed: true` after a written review
5. A credential signal is present (`AWS_PROFILE`, access key pair, container credentials, or web identity). Do not commit the values.
6. `boto3` installed for Bedrock, Athena, and Redshift. OpenSearch live search stays closed: the data-plane client is not bundled.
7. Bedrock `model_id` or `inference_profile` comes from config, not from a hard-coded resume claim.
8. If `guardrail_id` is set, `guardrail_compatibility_checked` is true for that model and Region. Guardrails still do not validate tool arguments.
9. Athena workgroup is the dedicated read-only workgroup. Set `output_location` with encryption, or `workgroup_enforces_output: true`.
10. Redshift has exactly one of `cluster_identifier` or `workgroup_name`, plus `db_user` limited to `USAGE` and `SELECT` on allowlisted views. Do not grant write privileges. Do not call batch execute.
11. AgentCore control-plane create/update/delete stays refused. A hosted gateway is a separate reviewed change, and it may expose only the read-only MCP tool list.

## What a sandbox record must include

- Git SHA, Region, model or workgroup identifiers, and the command
- `aws_call: true` only on responses from that run
- Provider token counts if the API returned them, otherwise `unavailable`
- Cost from a dated price table or a billing export, otherwise `unavailable`
- For SQL, the statement id or query execution id, bytes scanned, and confirmation fingerprint
- A statement that business data was synthetic

## What remains unavailable without that record

- Hosted-model answer quality
- Billed cost and any savings claim
- Live OpenSearch collection behavior
- A provisioned AgentCore Gateway
- Bedrock Knowledge Bases as a substitute for the application retriever
