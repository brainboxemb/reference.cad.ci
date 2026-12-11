# Jobs and task execution

A Job is a resolved plan for an explicit CI action. Its input specifies the action, scheduler and selected tasks. Its plan records the exact source SHA, configuration hashes, project paths, task selection and plan digest. A Scenario belongs to the independent test repository, not to the CI implementation.

## Resolve and execute

```mermaid
flowchart LR
    A[Job request] --> B[Resolve plan]
    B --> C[Execute selected tasks]
    C --> D[Task results]
    D --> E[Job conclusion]
```

Call [the Python CI entrypoint](ci.md#python-entrypoint) with the consumer root, project ID, Job ID, request and output directory. The explicit test action selects existing owner-local `test_<name>.py` files. The consumer's build.yml must enable test or job. No task registry or arbitrary command strings are accepted.

Single-root Jobs use their local ci.yml and build.yml; the caller supplies the Job's project ID. Multi-root Jobs use the declared project ID and hash the repository and project configuration. The resolver validates ownership, source and configuration before execution and rechecks the plan after execution.

## Scheduling and results

| Condition | Behavior |
| --- | --- |
| Selected task | Invoke the existing Python test process runner |
| Unselected task | Write a skipped result; start no process |
| Process exits successfully | Record success and exit code 0 |
| Process exits unsuccessfully | Record failure and the positive exit code |
| Process cannot start | Record failure and exit code 1 |
| Invalid configuration or changed source | Reject the Job |

Independent tasks continue after an ordinary process failure. A Job fails if any selected task fails. The local scheduler runs tasks sequentially; local-parallel runs independent tasks concurrently on one runner. Each task writes a result with its Job digest, source, task ID, status, exit code and elapsed time. Interrupted work may lack a result; do not infer a successful completion.

The reference implements only the test action in this explicit Job interface. Product builds and publication require separate owning modules. Historical matrix and registry-bearing records remain readable, but new local execution does not use a task registry or one GitHub runner per task.

## Verification

The independent test repository supplies the Job request, mock behavior and expected outcomes. It runs the installed CI implementation, checks its plan and results, and retains a small real-process baseline. Ordered mock responses apply only to sequential execution. See [CI architecture](ci.md) and [LOG design](run-evidence.md) for the execution and completed-run evidence boundaries.
