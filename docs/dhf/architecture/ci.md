# CI and build architecture

Candidate requirements; not executable qualification. Base: SCPF and legacy catalog.

| Owner | Responsibility |
|---|---|
| ci.yml | Branch, qualification, runtime and output policy |
| build.yml | Explicit work selection; no expanded model inventory |
| modules/ci | Branch validation, change classification, task planning |
| modules/build | Discovery, execution and durable build evidence |
| modules/verification | Product and infrastructure checks |
| modules/merge-policy | Authorized integration and strategy |
| modules/branch-cleanup | Safe cleanup |
| modules/pages | Site assembly, evidence and publication |
| site/ | Hugo configuration, style, layouts |
| .github/workflows | Thin orchestration calling tested entrypoints |

```mermaid
flowchart TD
  PR[Pull request] --> C[Validate branch and select qualification]
  C --> Q[Run independent checks]
  Q --> E[Record qualification evidence]
  E --> M[Authorized merge policy]
  M --> P[Permanent qualification or verified reuse]
  P --> B[Publish matching build scope]
  B --> H[Assemble and verify Hugo]
  H --> W[Publish matching Pages scope]
```

Draft and Ready use independent parallel checks; continue collecting evidence after failures without weakening the aggregate. Ready requires all selected mandatory checks on the exact candidate. PR qualification is read-only; a separate trusted operation may publish TEST. Docs-only changes do not invoke unrelated product checks. PR site validation does not deploy. Permanent output is qualified on the exact source or reuses only explicitly allowed exact tree/run/dependency/selection evidence. Prefer pinned dependencies and least privilege; no secrets in PR jobs. No multiline shell programs in workflows. Measure elapsed and job time, invocations and selection; target PR <=120 s for agreed workloads without dropping checks.

Use existing selection/discovery and batch execution, not a new framework. Library, catalog and Rust tool may have distinct product tasks. Use isolated acceptance fixtures to demonstrate equal lifecycle. See [merge](merge-policy.md), [publication](publication.md) and [audit](../verification/audit.md).
