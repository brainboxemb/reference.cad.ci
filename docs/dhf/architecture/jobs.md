# Jobs and task execution

A Job is a resolved Test Plan, not a workflow language. It describes selected owner-local tasks, exact source revision, configuration hashes and scheduling constraints. A Run is a concrete GitHub workflow execution; an attempt is one execution of that Run. A Scenario belongs to the independent test repository and selects a Job and expected results.

```mermaid
flowchart LR
    S[Scenario or product selection] --> J[Resolve Job]
    J --> P[Immutable Test Plan]
    P --> M[GitHub matrix]
    M --> T[Existing owner task runner]
    T --> R[Task Results]
    R --> A[Workflow completed]
    A --> L[Independent LOG collection]
```

The existing CI project root and source unittest runner are reused. The first owner task registry is project-local tasks.yml (schema 1, task ID to exact test filename); build.yml must enable test or explicit job. A job-only fixture is excluded from ordinary host-test discovery, so deliberately failing scenario tasks never run as routine unit tests. Jobs contain selected task IDs, explicit selection reasons and the resulting plan digest, not commands or expected outcomes. The resolver validates ownership and source/configuration identities. Task workers independently re-resolve and compare the Job before executing. The workflow schedules matrix tasks independently with fail-fast false; no new scheduler. A nonselected task produces a skipped receipt, not a successful test claim. Actual unittest exit status is propagated. Task results carry exact Job digest, source, task ID, status and monotonic elapsed time. An interrupted worker may not produce a receipt; the independent LOG collector owns observed cancelled/skipped GitHub states and missing evidence.

The initial interface is limited to exact owner-local Python test files (no arbitrary command strings, task arguments, dependency graph or product adapters). Existing module and project CI behavior remains unchanged. Product build integration and public-safe Job record ingestion are future steps. The test repository exercises this using a minimal root and explicit scenarios. No write permission is granted to the Job execution path.

[CI architecture](ci.md) · [Run evidence](run-evidence.md) · [Current plan](../../notes/plan.md)

## Completion collection

The reviewed LOG collector accepts exact completed attempts from CI and Scenario CI only, by workflow path. The default-branch workflow_run listener never executes producer code. It records GitHub-observed metadata even if a Job fails or is cancelled. Scenario artifacts can now be collected in an explicitly read-only diagnostic projection. The collector validates the exact attempt-named archive inventory, source SHA, Job digest, task identities, selection and exit status; it records observed GitHub task step outcomes separately from producer-reported results. Missing or rejected artifacts remain explicit. The public write projection excludes all producer data. LOG itself is excluded to avoid recursion.
