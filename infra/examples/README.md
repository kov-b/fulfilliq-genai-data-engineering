# Optional cloud adapter notes

These are documentation-only least-privilege examples. The local baseline does not call AWS.

- Athena: dedicated workgroup, encrypted results, scanned-data cancellation, read-only IAM on allowlisted views.
- Redshift: Data API principal with USAGE/SELECT only on de-identified views.
- Bedrock: in-Region Converse; model IDs via config; no cross-Region routing unless explicitly reviewed.
- OpenSearch Serverless: vector collection for managed retrieval; application owns citations/filters.
