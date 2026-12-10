# CI system architecture

System design and implementation overview. See the current plan for tested and planned behavior. Base: SCPF and legacy catalog, with CBPF independent output boundaries. System-level responsibilities only; detailed executable architecture belongs to each module.

| Owner | Responsibility |
|---|---|
| ci.yml | Branch, test, runtime and output policy |
| build.yml | Explicit work selection; no expanded model inventory |
| [modules/ci](../../../modules/ci/docs/architecture.md) | Branch validation, change classification, task planning |
| modules/build | Product discovery, execution and build evidence |
| modules/verification | Product and infrastructure checks |
| modules/documentation | Controlled source/evidence projection for human and agent consumers |
| modules/pages | Hugo rendering, verification and site publication |
| modules/run-evidence | Common run record, capture, collection and archive; [pilot module architecture](../../../modules/run-evidence/docs/architecture.md) |
| [modules/merge-policy](../../../modules/merge-policy/docs/architecture.md) | Authorized integration and strategy |
| [modules/branch-cleanup](../../../modules/branch-cleanup/docs/architecture.md) | Safe cleanup |
| [modules/release](../../../modules/release/docs/architecture.md) | Versioned snapshot and release |
| site/ | Hugo configuration, style, layouts |
| .github/workflows/ | Thin orchestration calling tested entrypoints |

```mermaid
flowchart TD
    PR[Pull request] --> C[Validate branch and resolve plan]
    C --> Q[Independent selected checks]
    Q --> E[Test Results]
    E --> M[Authorized integration]
    M --> P[CI Build or verified reuse]
    P --> B[BUILD]
    S[Controlled documentation source] --> D[DOC]
    B --> D
    D --> H[PAGES]
    C -.-> L[LOG]
    Q -.-> L
    M -.-> L
    B -.-> L
    D -.-> L
    H -.-> L
```

The diagram is a data-dependency view, not a single serial workflow. [Output architecture](outputs.md) defines independent outputs, [configuration](configuration.md) defines resolution, [publication](publication.md) defines event paths and failure boundaries, [run evidence](run-evidence.md) defines diagnostic records. Merge and cleanup are separately triggered processes.

Draft and Ready use independent parallel checks; continue collecting evidence after failures without weakening the aggregate. Ready requires all selected mandatory checks on the exact candidate. PR Checks are read-only; a separate trusted operation may publish TEST. Docs-only changes do not invoke unrelated product checks. PR site validation does not deploy. Permanent output is tested against exact source or reuses only explicitly allowed exact tree/run/dependency/selection evidence. Prefer pinned dependencies and least privilege; no secrets in PR jobs. No multiline shell programs in workflows. Measure elapsed and job time, invocations and selection; target PR <=120 s for agreed workloads without dropping checks.

Use existing selection/discovery and batch execution, not a new framework. Library, catalog and Rust tool may have distinct product tasks. Use isolated multi-root acceptance fixtures to demonstrate equal lifecycle. See [merge](merge-policy.md) and [audit](../verification/audit.md).

## Integrated executable candidate

The central CI workflow discovers Python modules from module-local ci.yml files, then runs their existing tests independently. Its required reusable Pages workflow builds and verifies the four Hugo scope fixtures; no deployment. The isolated policy/release/log CI workflows are superseded by this single orchestration. Product execution, full BUILD/DOC/PAGES/LOG publication, merge/cleanup activation and immutable release are not accepted yet. See [multi-root planning](multi-root.md) and [distribution](distribution.md).

The reference's own CI is now implemented in [_local_root](../../../_local_root/README.md). It discovers and tests source packages directly, without using the distributed CI planner. Consumer workflow sources reside in `workflows/`; the independent test repository tests their installed copies. The reference's local Hugo check remains read-only. No consumer merge workflow is active in the reference repository.

Reference-local CI runs PR Checks for PRs targeting main, main pushes and manual dispatch. The distributed workflow source in `workflows/ci.yml` retains its main/dev/exp trigger set for integrated consumer trials. Keep these profiles distinct.

The stable workflow identifier remains `CI`; GitHub displays `PR Checks` or `CI Build` for each run. Unit Tests and Integration Tests identify the activities. Test Plan, Test Results and Test Report identify records.
