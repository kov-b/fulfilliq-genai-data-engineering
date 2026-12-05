# FulfillIQ V3 architecture diagrams

These Mermaid sources are intentionally stored in the build package so the implementation repository can render them in GitHub and reuse them in technical documentation. The execution PDF contains a visual trust-boundary version of the first diagram.

## Data, GenAI, and control flow

```mermaid
flowchart LR
  subgraph DATA[Data plane]
    A[Synthetic operations events] --> B[Raw Parquet / S3]
    B --> C[Pandas + SQL transforms, quality and drift checks]
    C --> D[Curated source-of-truth marts]
    D --> E[DuckDB local views]
    D --> F[Optional Athena / Redshift views]
  end
  subgraph AI[Policy-controlled GenAI plane]
    G[Catalog, runbooks, synthetic incidents] --> H[Redact + chunk + embed]
    H --> I[OpenSearch vector / pgvector / lexical fallback]
    U[Analyst] --> J[Input guardrail + policy gateway]
    J --> K[Citation-first RAG]
    K <--> I
    J --> L[SQL plan + AST policy]
    L -->|confirmed read-only only| E
    L -->|confirmed read-only only| F
    J --> M[Investigation state machine]
    M --> N[Read-only evidence tools]
    M --> O[Approval request artifact]
  end
  J --> P[Redacted audit + OTel trace + evaluation records]
```

## Tool authority boundary

```mermaid
flowchart TB
  U[User input] --> P[Application policy]
  R[Retrieved documents] --> P
  M[Model output] --> P
  P --> T[Typed tool gateway]
  T --> C[Catalog / runbook retrieval]
  T --> Q[Validated read-only query]
  T --> D[Quality / pipeline evidence]
  T --> A[Approval draft]
  T -. intentionally absent .-> X[Writes, DDL/DML, IAM, shell, deploy, ticket publish]
  Q --> V[Allowlisted views + least-privilege identity]
  P --> L[Redacted audit log]
```

## Investigator state model

```mermaid
stateDiagram-v2
  [*] --> Intake
  Intake --> CollectEvidence
  CollectEvidence --> RetrieveRunbook
  RetrieveRunbook --> Hypothesize
  Hypothesize --> ValidateWithReadOnlyQuery
  ValidateWithReadOnlyQuery --> Hypothesize
  Hypothesize --> DraftProposal
  DraftProposal --> PENDING_HUMAN_APPROVAL
  PENDING_HUMAN_APPROVAL --> ClosedAsAdvisory
  ClosedAsAdvisory --> [*]
```

The transition to `PENDING_HUMAN_APPROVAL` is terminal for the baseline agent. A future separately authorized human workflow may act outside the agent; it is not a tool transition.

