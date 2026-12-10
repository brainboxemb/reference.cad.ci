# Verification specification — output and run evidence infrastructure

Candidate; all cases NOT VERIFIED until exact run/attempt evidence is linked here. Requirements: [output infrastructure](../specifications/output-infrastructure.md). Use the existing multi-root test repository (lib, cad, tool), small deterministic fixtures, actual GitHub workflow attempts and independent assertions. Do not require SolidCraft to prove generic output or log behavior.

| Case | Stimulus | Expected result | Requirements |
|---|---|---|---|
| V01 | Successful full run with all roots | All selected results recorded, exact manifests, accepted scope only after authorization | OUT-01/02/05, CFG-01, LOG-01/02 |
| V02 | Change only lib; then shared configuration | Local selection only lib; shared change selects required roots; exclusion reason recorded | CFG-01/02, LOG-02 |
| V03 | Tool fails while lib passes | Both outcomes collected; aggregate gate fails; prior accepted BUILD unchanged | OUT-03/06, LOG-01/02 |
| V04 | Cancel queued/running job; rerun failed attempt | Separate identities and final statuses for each attempt, absent producer data explicit | LOG-01/02/05 |
| V05 | DOC-only source change | DOC source advances; prior BUILD identity retained; stale flag correct; no product execution | OUT-04/05 |
| V06 | Pages-only style change | Only matching site scope changes; same upstream DOC/BUILD identities; zero CAD invocations | OUT-02/04/06 |
| V07 | Stale or wrong scope/SHA/manifest digest; conflicting publication | Reject before replacing accepted ref; decision recorded | OUT-03/05/06 |
| V08 | MAIN/TEST/DEV/EXP and concurrent project/scope output | No collisions or unrelated changes; unchanged identities preserved | OUT-02/06 |
| V09 | Overlapping fixture tasks and missing queue timestamp | Correct wall vs job sum, monotonic task duration, unknown queue not invented | LOG-03 |
| V10 | Invalid config, branch override or escaping root | Fail closed before work; requested/effective decision or validation failure logged | CFG-02, LOG-02 |
| V11 | Corrupt/oversized archive, synthetic secret marker, untrusted PR payload | Reject or redact as required; never execute payload; no secret in durable/public record | LOG-04 |
| V12 | Repeated and concurrent collector requests; missing artifact | Idempotent append; all run IDs retained; partial state/recovery receipt without rerunning product | LOG-05 |
| V13 | Expired raw log and retrieval of compact record | Availability/expiry accurate; structured history still readable; cost measured | LOG-04/06 |
| V14 | Compare human summary and machine record | Same selection, outcomes, timings and source identities; no separate authority | LOG-06 |
| V15 | PR, DEV, MAIN, EXP, TEST, rerun and missing timing metadata; duplicate collection | Timestamp-first recognizable names, exact canonical run/attempt identity, independent rerun path, explicit unknown markers, stable finalized path and index lookup | LOG-07 |

Before live tests: unit-test schema validation, safe parsing, timing calculations, configuration resolution and ref update rules. Then read-only GitHub collector pilot, including deliberately failed/cancelled runs; verify permissions and event delivery. Enable writes only after safety checks. Retain source SHA, run ID/attempt, artifact/digest and actual observed result for each case. Record elapsed run time, storage bytes/run and retrieval cost. No new framework.

Acceptance blocks further production adoption; a green host-check matrix is not acceptance of these cases.
