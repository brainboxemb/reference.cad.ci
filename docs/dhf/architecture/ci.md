# CI system architecture

Status: candidate. This document describes the overall system, module boundaries and workflow orchestration. It does not own internal module design or detailed acceptance criteria.

## System components

| Component | Responsibility | Detailed architecture |
|---|---|---|
| Root ci.yml | Durable branch, qualification, runtime and output configuration | Configuration owner: CI |
| Root build.yml | Explicit work selection; no expanded model inventory | Configuration owner: CI/build |
| modules/ci | Branch validation, change classification, task planning | [Module architecture](../../../modules/ci/docs/architecture.md) |
| modules/build | Discovery, execution and durable build evidence | Planned |
| modules/verification | Product and infrastructure checks | Planned |
| modules/merge-policy | Authorized integration and strategy | [Module architecture](../../../modules/merge-policy/docs/architecture.md) |
| modules/branch-cleanup | Safe cleanup | [Module architecture](../../../modules/branch-cleanup/docs/architecture.md) |
| modules/pages | Site assembly, evidence and publication | Planned |
| modules/release | Versioned release execution | Planned |
| site/ | Hugo configuration, style, layouts | [Website architecture](website.md) |
| .github/workflows/ | GitHub event orchestration; calls executable modules | Workflow index below |

The reference repository owns the reusable executable software, its tests and module documentation. Consumers receive a qualified copy; see [distribution](distribution.md).

## Workflow index

These are separate event-driven processes, not sequential stages inside one workflow. The table describes target behavior; current candidate scope is read-only policy qualification.

| Workflow | Trigger | Executable owners | Output |
|---|---|---|---|
| ci.yml | PR, permanent push, dispatch | CI, Build, Verification | Qualification evidence; permanent build scope when accepted |
| merge-policy.yml | Authorized PR comment | Merge Policy | Integration result; permanent CI and cleanup dispatch |
| branch-cleanup.yml | Merge event or authorized sweep | Branch Cleanup | Eligible temporary refs removed, decisions reported |
| pages.yml | Site-related PR or trusted dispatch | Pages, Hugo | Preview verification or accepted site deployment |
| release.yml | Authorized release process | Release, Build, Verification | Immutable release and qualification evidence |

```mermaid
flowchart TD
    PR[Pull request] --> CI[CI workflow]
    CI --> Q[Qualification evidence]
    CMD[Authorized merge command] --> M[Merge Policy]
    Q --> M
    M -->|Accepted integration| P[Permanent CI]
    M -->|Dispatch| C[Branch Cleanup]
    P -->|Qualified output| B[Matching build scope]
    B -->|Trusted dispatch| H[Pages and Hugo]
    H -->|Verified output| W[Matching site scope]
    S[Site-related PR] --> V[Read-only Hugo preview]
```

Qualification, cleanup and publication have separate failure paths. A failed gate does not authorize a later mutation; previous accepted scope output stays intact. The diagram does not imply a failed cleanup blocks permanent qualification or vice versa.

## Cross-module requirements

Draft and Ready use independent parallel checks; continue collecting evidence after failures without weakening the aggregate. Ready requires all selected mandatory checks on the exact candidate. PR qualification is read-only; a separate trusted operation may publish TEST. Docs-only changes do not invoke unrelated product checks. PR site validation does not deploy. Permanent output is qualified on the exact source or reuses only explicitly allowed exact tree/run/dependency/selection evidence. Prefer pinned dependencies and least privilege; no secrets in PR jobs. No multiline shell programs in workflows. Measure elapsed and job time, invocations and selection; target PR <=120 s for agreed workloads without dropping checks.

Use existing selection/discovery and batch execution, not a new framework. Library, catalog and Rust tool may have distinct product tasks. Use isolated acceptance fixtures to demonstrate equal lifecycle. See [merge policy](merge-policy.md), [publication](publication.md) and [audit](../verification/audit.md). Detailed internal flows and source/test links belong in the owning modules; do not duplicate them here.

## Multiple product roots

An optional project-root mapping supports independent library, catalog and tool roots using shared CI infrastructure. See [multi-root architecture](multi-root.md). This is a candidate planning layer; execution and publication are not yet integrated.
