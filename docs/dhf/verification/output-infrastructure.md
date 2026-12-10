# Verification specification — output and run evidence infrastructure

Candidate; cases remain NOT VERIFIED except the explicitly bounded pilot evidence below. Requirements: [output infrastructure](../specifications/output-infrastructure.md). Use the existing multi-root test repository (lib, cad, tool), small deterministic fixtures, actual GitHub workflow attempts and independent assertions. Do not require SolidCraft to prove generic output or log behavior.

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

## First observed run-evidence slice — 2026-12-10

Exact collector source: [6d9811a](https://github.com/brainboxemb/reference.cad.ci/tree/6d9811a9fb6081a7e3f5a30b1023200c227aa6e1). [Reference CI run 48567000843](https://github.com/brainboxemb/reference.cad.ci/actions/runs/48567000843): 22/22 unittest cases passed. Independent acceptance source: [5a12a064](https://github.com/brainboxemb/reference.cad.ci.test/tree/5a12a064b9c9d007461bd664a2f64b98d8d63ce6), [run-evidence job 149224763290](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48567098093/job/149224763290): 5/5 independent checks passed.

| Observation | Result |
|---|---|
| Successful attempt 48561022293/1 | `20261210T135151Z_0032s_pr_4_ci_48561022293_a1`; 32 s completed-attempt API wall proxy; 48 s job sum; four green jobs |
| Failed attempt 48565843920/1 | `20261210T141648Z_0029s_pr_4_ci_48565843920_a1`; 29 s wall proxy; 53 s job sum; four green jobs, one failed job |
| Structured record artifact | [16414243554](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48567098093/artifacts/16414243554), 7372 bytes compressed for two partial records; digest sha256:b5ccffa033aad5a6829682a853ecee2fced1ec48603cbc232d505792f614e077 |
| Original event/config producer receipt | [16416505259](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48567098093/artifacts/16416505259), 703 bytes compressed; digest sha256:2e635fcccd8cb5ee16d2bf2315f21c2af8f732eae294fd21496b23288a06eb27 |

Both pilot artifacts have API-reported expiry 2027-03-10T14:23:03Z. Both raw GitHub archives were observed and hashed; raw bytes are **not retained** by the pilot. The receipt captures exact original event/checkout identity and requested root configuration digest, but is not yet ingested by the final collector. Initial live failure 48565843920 exposed mutable GitHub PR associations and was corrected with regression tests; it is retained as a real failure fixture, not hidden.

V03, V04, V09, V13, V14 and V15 have bounded partial evidence only: actual success/failure separation, observed timing, naming, current producer identity and artifact integrity. No full requirement is marked accepted. Live cancellation/rerun, complete producer decision/plan ingestion, automatic completed-run collection, durable concurrent LOG append, raw retention, TEST authorization and BUILD/DOC/PAGES isolation are still open.
