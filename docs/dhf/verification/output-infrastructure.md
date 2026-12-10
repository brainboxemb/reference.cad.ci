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

## Receipt ingestion and actual planning evidence — 2026-12-10

| Slice | Exact executable source | Evidence |
|---|---|---|
| Receipt ingestion | [f7d2cac](https://github.com/brainboxemb/reference.cad.ci/tree/f7d2cac24751b3830aa86d1db4f504cefc189058) | [29/29 unit tests](https://github.com/brainboxemb/reference.cad.ci/actions/runs/48568895874); [6/6 independent checks](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48568991282) |
| Host planning evidence | [98acb2e](https://github.com/brainboxemb/reference.cad.ci/tree/98acb2e7ba07c9ee312e6fb51c2b6afb3e1d9a93) | [22 CI + 32 merge + 11 cleanup tests](https://github.com/brainboxemb/reference.cad.ci/actions/runs/48569378462); [full test repository run](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48569491099) green, including 2 new independent host plan checks |

The collector ingested real run 48567098093/1, artifact 16416505259, verifying its API identity, digest and bounded JSON structure. Output `20261210T142302Z_0039s_pr_4_ci_48567098093_a1` contains original event and requested config as producer-reported data, not verified qualification. Historical base and tested-tree acceptance fields remain unknown. The CI owner now emits the actual host-test matrix, root and host-test decision codes, consumed configuration subset, plan digest, producer checkout SHA and monotonic planning time. The plan was independently checked against full, focused and shared-change fixtures.

[Host plan artifact 16415164043](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48569491099/artifacts/16415164043) is 766 compressed bytes; SHA-256 4afb4696403c0fcccf7a5c1d0ffa266e4322b05747ae8ec15e6f449ed5f86648. [Structured collector artifact 16415194035](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48569491099/artifacts/16415194035) contains three historical partial records (12687 compressed bytes). Both expire 2027-03-10T14:34:45Z. Actual CI plan ingestion, verification of producer assertions, permanent append and safe raw retention remain open. No full infrastructure requirement is marked accepted.

## Combined run and planning evidence — 2026-12-10

Exact collector source [a636764](https://github.com/brainboxemb/reference.cad.ci/tree/a636764401e416d89e2df17283583a121d063d2a): [36/36 unit tests passed](https://github.com/brainboxemb/reference.cad.ci/actions/runs/48571391387). Independent source [b0b6185](https://github.com/brainboxemb/reference.cad.ci.test/tree/b0b6185be102dfc656a3f377dbe6ea6cdbae4f8a): [7/7 run evidence checks passed](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48571497553/job/149240458945). All five workflow jobs reported success. The collector read actual run 48569491099/1 with original event artifact and plan artifact 16415164043, validating its digest and structure. The resulting `20261210T143444Z_0037s_pr_4_ci_48569491099_a1` directory combines requested configuration, consumed host-check configuration, actual matrix, six reasons and producer-monotonic planning time. The combined four-record pilot artifact [16418146192](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48571497553/artifacts/16418146192) is 18665 compressed bytes. The entire record remains diagnostic and partial. Task results, durable archive, automatic completion event and raw retention remain unverified. No full infrastructure requirement is marked accepted.

## Local archive and remote transport — 2026-12-10

| Slice | Evidence | Result |
|---|---|---|
| Append-only local Git archive | [reference run 48572039638](https://github.com/brainboxemb/reference.cad.ci/actions/runs/48572039638), [test run 48572118007](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48572118007) | 42/42 unit, 8/8 independent checks, four real records and no-op repeats |
| Remote lease transport and restricted projection | [reference run 48574875361](https://github.com/brainboxemb/reference.cad.ci/actions/runs/48574875361), [independent job 149253469568](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48575135656/job/149253469568) | 47/47 unit, 9/9 independent run/archive/publication checks; competing file-based remote writer and denial tested |
| Test repository LOG initialization | [log ref](https://github.com/brainboxemb/reference.cad.ci.test/tree/log) at 5d4c8a26782d3e8debcb149954de13e360b7e398 | Empty index, generated ref only; no run publication |
| Default branch collector proposal | [test PR #6](https://github.com/brainboxemb/reference.cad.ci.test/pull/6), [baseline CI](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48575038041) | Existing PR CI green; actual workflow_run delivery untested; read-only |

Remote transport is exercised on a disposable file-based remote; GitHub authentication, permissions, actual lease push and automatic completion delivery are not yet live-qualified. No default branch merge, no write-enabled workflow, no complete raw retention. The metadata-only candidate is separate from the richer diagnostic artifacts, which remain temporary. V12 and V15 have further bounded evidence, not full infrastructure acceptance.
