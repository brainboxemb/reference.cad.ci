# Output and run evidence requirements

Candidate verification requirements for issue #9. Design authorities: [outputs](../architecture/outputs.md), [configuration](../architecture/configuration.md), [run evidence](../architecture/run-evidence.md), [publication](../architecture/publication.md). Requirements identify observable behavior; implementation remains unqualified.

| ID | Requirement |
|---|---|
| OUT-01 | BUILD, DOC, PAGES and LOG have separate ownership and output identities. |
| OUT-02 | MAIN, TEST, DEV and EXP remain independent; project outputs cannot collide. |
| OUT-03 | Failed, cancelled, stale or incomplete candidates cannot replace accepted product output. |
| OUT-04 | DOC-only and PAGES-only work cannot execute CAD or product build tasks. |
| OUT-05 | Output manifests bind exact source, producer, upstream evidence and files; stale/missing evidence is explicit. |
| OUT-06 | Publication validates inputs and expected target; unrelated projects/scopes and historical evidence are preserved. |
| CFG-01 | Requested and effective config, revision, dependencies and selection plan are traceable; no expanded inventory in workflows. |
| CFG-02 | Unauthorized selection overrides, ambiguous config and unsafe roots are rejected. |
| LOG-01 | Every CI/build run attempt has final outcome and archive identity, including failure and cancellation. |
| LOG-02 | Plan, actual results, decisions and reasons are distinct and linked; missing observations are explicit. |
| LOG-03 | Timings distinguish wall, queue, job sum and task spans; overlap is not misrepresented. |
| LOG-04 | Raw and structured records have integrity, retention and availability metadata. No secret leakage or untrusted execution. |
| LOG-05 | Concurrent append and repeated collection preserve all records; missing data is recoverable without rewriting history or rerunning builds. |
| LOG-06 | Human summary and agent-readable records refer to the same evidence; retrieval cost and storage growth are measured. |
| LOG-07 | Completed attempt directories are chronologically readable (UTC timestamp, wall duration, PR/lane, workflow, run ID and attempt); canonical identity and idempotence do not depend on the display name. Unknown metadata is explicit. |

The pilot's proposed raw retention is not a final long-term retention approval. Final schema, reason-code list and mandatory evidence fields must be accepted with the pilot before general distribution.
