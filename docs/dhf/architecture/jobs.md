# Jobs and task execution

A Job is a resolved plan for a CI action. The top-level Python entrypoint is described in [CI architecture](ci.md). It describes selected owner-local tasks, exact source revision, configuration hashes and scheduling constraints. A Run is a concrete GitHub workflow execution; an attempt is one execution of that Run. A Scenario belongs to the independent test repository and selects a Job and expected results.

```mermaid
flowchart LR
    S[Scenario or product selection] --> J[Resolve Job]
    J --> P[Immutable Test Plan]
    P --> M[Local runner]
    M --> T[Existing owner task runner]
    T --> R[Task Results]
    R --> A[Workflow completed]
    A --> L[Independent LOG collection]
```

The existing CI project root and source unittest runner are reused. The requested Python test name resolves directly to the existing owner-local unittest file test_<name>.py. No task registry or additional configuration file is used. build.yml must enable test or explicit job. A job-only fixture is excluded from ordinary host-test discovery, so deliberately failing scenario tasks never run as routine unit tests. Jobs contain selected task IDs, explicit selection reasons and the resulting plan digest, not commands or expected outcomes. The resolver validates ownership and source/configuration identities. Task workers independently re-resolve and compare the Job before executing. Keep all short tasks of a Job on one runner. The local execution helper reuses the existing unittest subprocess runner; independent parallel tasks may execute concurrently on that same machine. No new runner for a skipped task. Legacy matrix evidence is retained for compatibility, not the default execution model. A nonselected task produces a skipped receipt, not a successful test claim. Actual positive unittest exit status is propagated. A process-start error is recorded as failure with exit code 1; other independent selected tasks still run. Task results carry exact Job digest, source, task ID, status and monotonic elapsed time. An interrupted worker may not produce a receipt; the independent LOG collector owns observed cancelled/skipped GitHub states and missing evidence.

The initial interface is limited to exact owner-local Python test files (no arbitrary command strings, task arguments, dependency graph or product adapters). Existing module and project CI behavior remains unchanged. Product build integration and public-safe Job record ingestion are future steps. The test repository exercises this using a minimal root and explicit scenarios. No write permission is granted to the Job execution path.

[CI architecture](ci.md) · [Run evidence](run-evidence.md) · [Current plan](../../notes/plan.md)

## Completion collection

The reviewed LOG collector accepts exact completed attempts from CI and Scenario CI only, by workflow path. The default-branch workflow_run listener never executes producer code. It records GitHub-observed metadata even if a Job fails or is cancelled. Scenario artifacts can now be collected in an explicitly read-only diagnostic projection. The collector validates the exact attempt-named archive inventory, source SHA, Job digest, task identities, selection and exit status; it records observed GitHub task step outcomes separately from producer-reported results. Missing or rejected artifacts remain explicit. The public write projection excludes all producer data. LOG itself is excluded to avoid recursion.

## Performance baseline

Owner correction: planning, execution and verification of short scenarios must share one runner and one setup. Run all finite baseline scenarios as one suite in one workflow attempt. A separate cancellation-only attempt is necessary to observe actual GitHub cancellation; never mix the deliberate wait into the normal performance baseline. Preserve individual scenario outcomes rather than interpreting an expected task failure as an infrastructure failure. Measure setup/queue overhead separately from actual Job planning and task execution. Do not implement workflow logic as inline Python or shell programs.

The single-runner suite retains one bounded archive. LOG reads the grouped plans, receipts and measured suite duration with one artifact download. Individual task outcomes are producer-reported; GitHub observes the suite runner only. The previous matrix evidence format is supported for historical reading. Public LOG publication still excludes producer data pending the publication safety gate.

The reference's own small source test suites likewise share a single runner and environment. The local CI tool owns discovery, dependency setup and test execution; workflow YAML only calls it. This change does not alter consumer CI or independent Pages builds.

## Standalone consumer roots (issue #36)

A single consumer with a local profile and source/tests roots can resolve and execute a Job with its own directory as the repository argument. It does not read an enclosing CI configuration or sibling product roots. Its plan uses owner root `.` and local configuration paths; Git supplies the actual containing checkout revision. The existing multi-root entrypoint and historical diagnostic format remain supported. The fixture's external test installs the selected reference snapshot into the consumer root before executing; the source checkout is not the runtime import path. No new configuration file is introduced. The owner removed tasks.yml from current execution. New plans hash only the existing ci.yml and build.yml files; historical registry-bearing plans are still readable as evidence.
