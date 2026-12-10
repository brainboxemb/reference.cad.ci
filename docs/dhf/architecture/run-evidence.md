# Run evidence and logging infrastructure

Status: candidate design, issue #9. One common evidence format across workflows and modules. This is diagnostic infrastructure, not a new execution framework or a substitute for qualification.

## Coverage and ownership

Every CI/build run and attempt must have an identity and final archive record, including failed, cancelled, timed-out, skipped and never-started jobs where GitHub reports them. Apply the same mechanism to Documentation, Pages, Merge Policy, Branch Cleanup and Release after the CI pilot. The collector itself is excluded from automatic collection to prevent recursion; its own failures are visible in Actions and the archive health report.

Each executable owner emits records from decisions and work it already performs. The shared run-evidence module owns schema, capture helpers, validation, final collection, archive and human/agent views. GitHub is authoritative for workflow/job status and timestamps; modules are authoritative for their actual decisions and task measurements. A collector must not infer why a task was skipped if the producer did not record the reason.

```mermaid
flowchart TD
    G[GitHub workflow event] --> I[Initialize run identity]
    I --> C[Record requested and effective config]
    C --> P[Record plan and decision reasons]
    P --> J[Independent jobs and tasks]
    J --> E[Per-job records and logs]
    E --> A[Upload records even on failure when possible]
    G --> F[GitHub completed-run event]
    A --> F
    F --> R[Trusted collector: exact attempt metadata and logs]
    R --> V{Validate provenance and completeness}
    V -->|Complete| L[Append run archive]
    V -->|Missing or invalid data| M[Append partial record and missing reasons]
    M --> H[Archive health and bounded recovery]
    L --> S[Human summary and agent index]
```

A completed-run collector is necessary because the original run cannot know its final GitHub conclusion or reliably execute cleanup after cancellation. A trusted reconciliation dispatch repairs missed collection, expired/missing inputs being explicitly recorded. It does not rerun product work. First test the actual GitHub event and rerun semantics before enabling permanent writes.

## Run identity and files

Use chronological, human-readable names for completed run attempts. The owner requests timestamp first, duration next, then recognizable PR or permanent lane identification.

Proposed directory format:

```text
<YYYYMMDD>T<HHMMSS>Z_<duration>s_<context>_<workflow>_<run-id>_a<attempt>
```

Timestamp is the observed attempt start in UTC, to second precision. Duration is the completed attempt wall time in seconds, rounded to the nearest whole second with a minimum of four digits (never truncated); precise timing stays in timing.json. If start or duration is unavailable, use an explicit unknown marker rather than inventing a value. Use the attempt creation timestamp only as an explicitly recorded fallback for missing start; if neither exists, use unknown-time. Do not use archive collection time.

| Context | Meaning |
|---|---|
| pr_<number> | Pull request; target scope separately recorded |
| main | Permanent MAIN operation |
| dev | Permanent DEV operation |
| exp | Permanent EXP operation |
| test | Authorized TEST operation, not ordinary PR feedback |
| pr_unknown | PR event with no uniquely verified PR association |
| other | Other or unresolvable operation |

Examples (illustrative, not actual archived runs):

```text
runs/
  20261210T135136Z_0027s_pr_8_ci_48560959318_a1/
  20261210T135300Z_0018s_dev_ci_48561000001_a1/
  20261210T135500Z_0009s_main_pages_48561000002_a1/
  20261210T135700Z_0012s_test_pages_48561000003_a1/
  20261210T135900Z_0031s_exp_ci_48561000004_a1/
```

Logical record root is log/<run-name>/ locally and runs/<run-name>/ in the proposed LOG ref. During execution, staging uses the immutable repository ID/run ID/attempt key because final duration is not known yet. The collector derives the final display name only after completion, from verified metadata and the authorized run purpose. The workflow token is a stable validated workflow identifier (e.g. ci, pages, merge-policy), not arbitrary title or branch text. Unknown duration uses unknown-duration in place of the seconds token; an unresolved PR number must not be invented.

Canonical identity remains repository ID + GitHub run ID + attempt, independent of the display name. Reruns get their own timestamp, duration and attempt suffix. Deduplicate by canonical identity, not display name; preserve the first finalized path and append recovery receipts if missing data is recovered later. Never rename an accepted historical directory because metadata or duration was corrected. A generated run index maps canonical identities to paths and supports filtering by context, workflow, outcome and source. No need to parse names to recover authoritative fields. Sort by UTC timestamp for human navigation; unknown timestamps are separately identified in the index.

| File | Authority and contents |
|---|---|
| manifest.json | Schema, repository name/ID, workflow path/revision, event, run ID, attempt, run URL, head ref/SHA, base ref/SHA if applicable, actual tested tree/commit when observed, intended scope, collector revision, GitHub conclusion, display name and its timestamp/duration basis, completeness, file inventory |
| configuration.json | Requested source config identities and allowlisted effective values, branch policy, execution settings, reference version, runtime/dependency pins; source paths and digests |
| plan.json | Resolved project/module/model/task/check inventory, prerequisite edges, expected outputs, full/focused/reuse mode and plan digest |
| decisions.json | Ordered owner decisions with stable reason codes, affected item, selected/excluded outcome and linked inputs |
| timing.json | GitHub workflow/job timestamps, queue and wall time, job duration sum, task spans, observed process/RPC counts where meaningful |
| results.json | Per-project/module/task status, attempts, failure class, exit code where available, result/log references, missing expected records, reuse/publication receipts |
| summary.md | Generated concise human report from those same records, not another authority |
| jobs/<job-id>/ | Separate producer records and stdout/stderr references; never concurrent writes to one JSON file |
| github/ | Raw GitHub job/workflow log archive or its verified storage reference and digest |

A task uses a stable owner/project/task ID and a unique execution ID for repeated work. Task spans contain start/end UTC for correlation and monotonic elapsed seconds for duration. Record only observed values; unavailable fields are null with a reason. No invented measurements or success on missing evidence.

### Example decision

```json
{
  "sequence": 3,
  "owner": "ci",
  "subject": "project:cad",
  "decision": "excluded",
  "reason": "ROOT_UNCHANGED",
  "inputs": ["plan.json#changed_paths", "configuration.json#roots"]
}
```

Suggested reason codes: ROOT_CHANGED, ROOT_UNCHANGED, SHARED_CHANGE, FULL_REQUIRED, DOCS_ONLY, BRANCH_REJECTED, PREREQUISITE_FAILED, REUSE_ACCEPTED, REUSE_REJECTED, PUBLISH_ACCEPTED, PUBLISH_REJECTED. Code definitions and required fields become a versioned specification; messages are human explanations, not machine decision keys.

### Timing semantics

| Metric | Definition |
|---|---|
| Workflow wall | Final observed completion minus run-attempt start; where GitHub exposes only completed-attempt updated_at, label it a completion proxy and record source timestamps |
| Queue | Observed job start minus job creation/queue timestamp when available; otherwise unknown |
| Job sum | Sum of observed job durations; overlaps count, not wall time or billed minutes |
| Task elapsed | Monotonic end minus start in producing process |
| Preparation / execution / verification / publication | Named spans, may nest or overlap; do not sum inclusive spans as exclusive work |
| Resource counters | Actual workers, process starts, API/RPC calls and artifact sizes when available |

Use comparable workloads, config/runtime/reference identity and runner platform for performance comparisons. Collect timing from existing execution paths, not extra product executions.

## Retention and storage decision

Proposed pilot: append compact structured records to one protected LOG branch indefinitely (until an approved retention policy changes); retain raw per-attempt logs as compressed GitHub artifacts for 90 days or the repository's lower permitted limit. Keep raw archive hash, size, artifact ID, retention/expiry and availability in the durable record. After expiry mark raw logs unavailable; never claim their bytes are still retained. Archive collection failures must remain visible.

This is a cost-controlled candidate, not an agreement to discard required long-term raw logs. Measure per-run structured and compressed sizes, projected monthly storage and retrieval effort during the pilot. Decide whether complete raw logs require a longer-lived archive before reference acceptance. Do not put unlimited verbose traces into Git by default or create an external logging service. Accepted product evidence remains governed by BUILD retention, independently of LOG.

## Security and failure handling

Capture only allowlisted effective configuration; do not dump process environments, tokens, credentials or arbitrary command arguments. Redact and bound raw logs before durable copying; GitHub masking alone is not proof of safe publication. Treat PR logs and artifacts as untrusted data. Privileged collector uses reviewed stable code, exact run/attempt API records, safe archive parsing and strict file/size limits; it does not check out or execute PR code. Fork and public-repository cases require explicit leakage review. Keep raw logs out of public Pages and agent projections by default.

Use per-job immutable artifacts named by run/attempt/job, no shared file writes. Archive by compare-and-swap against the observed LOG ref; on concurrent append retry from the latest ref with a bounded retry count, preserving all other runs. Exact repeat is idempotent. Conflicting bytes for a finalized identity fail and require review; append a separate recovery receipt for later missing data, not silent replacement. Missing records yield partial/unknown, not success. Archive failures never trigger product publication or erase prior evidence.

## Existing reusable inputs

- [Catalog performance summary](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/fd07d5d1d0341fcddc5ab5399551f2b74091ac26/modules/build/src/cad_model_build/performance_summary.py) already renders measured phase/worker/RPC data.
- [Catalog verification history](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/fd07d5d1d0341fcddc5ab5399551f2b74091ac26/modules/ci/src/cad_model_ci/verification_history.py) already binds GitHub attempt and artifact identity.
- [CBPF qualification architecture](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/bc3064d91210dbbad967da9184786a335ed24f28/docs/dhf/architecture/development.md) already records resolved plan, actual checks, environment and reuse receipts.

Reuse these records and adapters where possible. First implement the minimum capture/collector slice in the test repository; no external service, new test framework or generic tracing dependency.

First implementation: [run-evidence module](../../../modules/run-evidence/docs/architecture.md). The initial read-only pilot uses a completed-attempt API timing proxy, explicitly labels partial records and observes raw ZIP size/hash without retaining the bytes. TEST purpose receipt, producer instrumentation and durable retention remain open.

Live pilot finding: the GitHub attempt API updates associated PR head/base fields when the PR advances. Use its unique run-linked PR number for diagnostic naming only, with matching repository and head ref. Preserve exact run head independently; store mutable association separately and leave historical base/scope unknown until an original producer receipt is available. Do not lose the readable PR label just because the current PR has advanced.

Producer receipt pilot: capture original event identity (including PR base/head), actual checkout commit/tree, workflow SHA and exact tracked requested configuration digests. This is emitted by the executing job, not reconstructed from mutable GitHub PR metadata. Effective configuration and selection reasons remain the CI owner's responsibility. Receipt ingestion is implemented for the pilot artifact; full producer coverage remains open.

The pilot now ingests the CI owner's actual host-check matrix, decision reasons, consumed configuration subset and monotonic planning duration from the exact run-attempt artifact. These remain producer-reported diagnostic data; full repository coverage and actual task results are explicit gaps. See the [verification specification](../verification/output-infrastructure.md).

Owner approved a single LOG ref per repository. Initial public publication pilot is restricted to API-observed run metadata, not arbitrary producer artifacts or raw logs. The test repository is public; full producer and raw-log retention require a separate leakage and retention decision. Completion collection workflow is proposed on default branch in test PR #6; it is read-only until actual event delivery is qualified. Remote transport uses the exact Git lease with bounded retry.

## Public metadata and read-only diagnostics

Issue #20 separates the API-only public projection from the producer-reported Job diagnostic projection within the existing completion collector. One attempt/jobs API collection and one runner suffice. The diagnostic artifact can retain bounded validated Job evidence, but only the separately staged API metadata is eligible for durable LOG append. Preserve the existing append-only identity, exact lease and retry rules. Public producer data and raw log retention remain outside this pilot. Independent acceptance must verify actual completion events and publication isolation before enabling writes in the test repository.

## Separate archive scopes

Owner decision 2026-12-10 (issue #22): repository-local CI and fixture execution use separate LOG directories on the same ref. The trusted default-branch collector supplies a reviewed workflow-path mapping using repeated `--archive-scope WORKFLOW=PATH` options. For the independent test repository, map `.github/workflows/ci.yml` to `_local_root` and `.github/workflows/scenario.yml` to `fixtures/minimal`. The latter workflow owns only the minimal fixture. Never route by producer-controlled scenario inputs, PR content or artifact values. Additional fixtures require explicit reviewed workflow ownership. Keep one repository-wide index for immutable run/attempt identity and per-scope indexes for navigation. Every index uses repository-relative paths. The archive persists the reviewed mapping in scope-map.json; existing entries may not be reassigned, while new workflow mappings can be added. New records are written to `<scope>/runs/<name>`; the first scoped append migrates legacy flat metadata records without changing bytes or identities, preserving their original paths in previous Git commits. This owner-approved layout migration is the explicit exception to the normal rule against renaming accepted records. Migration and append use the same lease-protected commit; reject unknown workflows, invalid indexes or record digests. Unscoped consumers retain the existing layout. Detailed producer data and raw logs remain excluded from public storage.

## Health check and recovery planning

Issue #24 first slice: read-only `cad_reference_run_evidence.health` reads an explicitly supplied bare LOG archive and a bounded list of run IDs (up to 50, up to 20 attempts per run). It validates the global and scope indexes, exact record inventories, manifest/member digests and workflow ownership at one observed archive commit, with a 2000-record pilot limit. It queries each requested attempt, including prior attempts after a rerun. Missing completed attempts are distinguished from pending, ineligible, unavailable and conflicting observations. Compare only stable run identity, head SHA, workflow path and conclusion, not mutable PR associations or collector revision. Report archive integrity, scope and measured inspection durations. No job execution, ref writes, artifact downloads or extra CI runner. A recovery plan is only a list of missing eligible attempt IDs; integrity problems or unavailable/conflicting observations block it. Explicit run-ID coverage is not a full historical scan. Automatic discovery and trusted bounded recovery writes remain separate work; never replace a finalized record.

## Local recovery acceptance

Issue #27: `cad_reference_run_evidence.recovery` exercises recovery only on an explicitly supplied local bare archive. Run a fresh health check, reject blocked or oversized plans (maximum ten missing attempts), then collect and verify complete job inventories and stable identity/scope/outcome for every missing attempt before any append. Reject a changed archive head during planning. Reuse the public projection and existing append mechanism; exact already-present attempts need no recollection or writes. A failed append reports the failed attempt and earlier committed records; recovery is not a batch-atomic operation. A repeat rechecks health and only appends still-missing attempts. No remote push, recovery event, product rerun or permission change. Trusted live recovery remains a separate owner-approved gate.

## Bounded run discovery

The health command also accepts `--created-from UTC --created-through UTC` instead of explicit run IDs. Both endpoints are inclusive, second-resolution UTC, in the past and at most 31 days apart. Discover every status in that run-creation window, including active reruns; exclude workflows outside the reviewed mapping, not by their current outcome. Reject more than 500 listed runs, 50 eligible runs or 20 attempts per eligible run, duplicate identities, inconsistent pagination and out-of-window or foreign-repository rows. Recheck the eligible inventory and latest attempt identities after exact attempt inspection; a changed listing is an error, not a complete recovery plan. An empty eligible window still validates the archive. Report discovery timing and coverage explicitly. The window selects original run creation, not all attempts completed during the window; old runs rerun later require an earlier window or explicit run IDs. No schedule, live recovery write or additional CI runner is introduced.

## Diagnostic artifact references

Issue #25 first slice adds opt-in `--collect-artifact-reference` to the existing public collector. The reviewed current workflow names select exactly one expected artifact: own CI `acceptance-timing-<run>-<attempt>`, Scenario CI `scenario-suite-<run>-a<attempt>`. Require unique exact name, API run link, repository/head identity, creation within the exact attempt start/update interval, bounded size, SHA-256 digest and expiry. The artifact API does not expose a run-attempt field; the name and creation interval are the explicit binding basis. Never copy arbitrary names, URLs, branch text or contents. The compact API-only reference distinguishes available, expired, missing, rejected and unavailable; availability does not imply a complete artifact or verified producer claims (including cancelled attempts). Expiration is an observation at collection, not a live promise. A later expiry or changed reference does not authorize replacing a finalized record. Share the existing artifact inventory with optional Job diagnostics, without another fetch. Old collectors and records are unchanged unless explicitly enabled. Actual publication activation and per-scope performance summaries require independent acceptance.

## Read-only scope performance report

`cad_reference_run_evidence.scope_report` validates one local bare LOG snapshot and summarizes API-observed performance separately per reviewed scope, context (PR/MAIN/other lane) and conclusion. Never combine fixture and own-CI samples, or mix successful and failed outcomes. Report median, minimum, maximum, known samples and missing samples for wall completion proxy, run queue, complete observed job count, complete job elapsed sum and job queue sum. Incomplete inventories and unknown durations remain missing, not zero; job count is not distinct runner count and summed job durations are not wall time. Report diagnostic reference availability as observed at collection (including not-recorded for legacy records). JSON is the machine-readable output, Markdown a compact view. No API requests, archive writes, producer phase inference, runner setup inference or LOG-duration inference. Detailed phase reports require separately validated diagnostic evidence.

## On-demand attempt phase report

`cad_reference_run_evidence.phase_report` selects one exact archived attempt, validates its indexed record, and keeps API-observed timing distinct from producer-reported monotonic phase evidence. The archived reference must have an exact current API match on kind, identity, digest, size, creation time and expiry before downloading; missing, expired, changed or previously unrecorded references yield explicit unavailable states. Decode the bounded artifact only, reuse the existing Scenario suite validator and verify total versus phase sums. For own CI, validate the known acceptance-timing schema, seven reviewed stage names, source/reference SHA, status and finite stage/total durations. Future stage schemas require reviewed support. Producer evidence does not establish independent verification, runner setup or asynchronous LOG duration. No ref write, product rerun, scheduled API scan or durable producer content. This on-demand report is separate from the metadata-only scope report.
