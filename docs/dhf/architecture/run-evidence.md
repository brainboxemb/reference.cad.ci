# Run evidence and LOG

## Purpose

Record the result of a completed CI run. A failed or cancelled run must be recorded as such. LOG must not rerun product work.

## Data flow

```mermaid
flowchart LR
    A[CI run] --> B[Job plan and test results]
    A --> C[GitHub completion event]
    C --> D[LOG collector]
    B --> D
    D --> E[Diagnostic artifact]
    D --> F[Public LOG record]
```

The completion workflow reads the exact run ID and attempt number from GitHub. It collects the observed run and job status, source SHA and timestamps. If the run contains a Scenario artifact, the collector can read its bounded JSON plans and task results. These are producer-reported results, not independent verification. Missing or invalid artifacts are reported as unavailable.

## Stored records

The identity is repository ID, run ID and attempt. The display name includes UTC time, duration, context, workflow, run ID and attempt. Reruns have separate records. Unknown values remain unknown.

| File | Content |
| --- | --- |
| manifest.json | Run identity, outcome, inventory and availability |
| configuration.json | Configuration evidence, when available |
| plan.json | Resolved plan, when available |
| decisions.json | Task selection and reasons, when available |
| timing.json | Observed timestamps and durations; producer timings when available |
| results.json | Run and job outcomes; diagnostic task results when available |
| summary.md | Human-readable run summary |

GitHub run duration is an observed proxy, not the measured task duration. Job durations can overlap. Do not infer queue, setup or task time from a different measurement.

The test repository uses one LOG branch. Own CI records are stored under `_local_root/runs/`; standalone Scenario records under `fixtures/minimal/runs/`. A shared index identifies every attempt, and scope indexes support navigation. The public record may link to the current diagnostic artifact using its observed ID, digest and expiry.

## Publication

Only the reviewed completion workflow on main may append public records. It uses a pinned collector and a fixed workflow-to-directory mapping. Public records contain allowlisted GitHub metadata only; producer-controlled configuration, task contents and raw logs stay in separate diagnostic artifacts.

The archive uses an exact Git lease to preserve concurrent appends. An identical record is a no-op; a conflicting record is rejected. Existing records are not rewritten. If collection fails, report the failure; do not start a historical scan or rerun the CI Job.

## Verification and limits

Test the current Scenario's real results against mocked completion metadata and a disposable Git archive. Verify actual delivery with an explicit live workflow run, separately from routine PR Checks.

No historical scanning, automatic recovery, scope statistics or phase reporting is part of the current implementation. Raw-log retention and wider publication are not approved. Previous experiments and results remain in Git history.

[Module entrypoint](../../../modules/run-evidence/README.md) · [Output architecture](outputs.md)
