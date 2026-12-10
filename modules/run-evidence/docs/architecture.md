# Run evidence module architecture

Candidate first slice of [run evidence](../../../docs/dhf/architecture/run-evidence.md). No mutating GitHub operations.

| Source | Responsibility |
|---|---|
| [github.py](../src/cad_reference_run_evidence/github.py) | Read exact attempt and paginated jobs; optional bounded raw archive observation |
| [record.py](../src/cad_reference_run_evidence/record.py) | Validate identity, derive recognizable name, normalize observed timing and outcomes, stage manifest and summary |
| [__main__.py](../src/cad_reference_run_evidence/__main__.py) | Read-only CLI |
| [Tests](../tests/) | Independent fixture cases for name, identity, timings, missing data and archive |

The GitHub API exposes run_started_at and updated_at for a completed attempt. The latter is a completion proxy, explicitly recorded as such; no dedicated final completion timestamp is fabricated. A rerun cannot use the original run's creation time as its start. Job duration sum includes overlaps. PR naming uses the unique GitHub run-linked association matching the head ref and owning repository. GitHub updates the association's head/base after subsequent pushes; these observed values are stored separately as diagnostic association metadata, never as the original event base or qualification identity. Absent or ambiguous association gives pr_unknown. An original PR event receipt is required for exact historical base/scope. Permanent lane labels are derived from push/dispatch source branch. Authorized TEST classification needs a future purpose receipt; not inferred from arbitrary inputs.

The collector currently creates local candidates only and marks all records partial: configuration, plan, decisions, producer results, tested tree and exact workflow revision are not yet collected. It observes but never retains raw log contents; no secret redaction or public archive acceptance is claimed. Missing job inventory is recorded as incomplete. Producer capture, completed-run event, durable append, reconciliation, raw retention and TEST receipt are subsequent slices.

## Producer receipt pilot

[capture.py](../src/cad_reference_run_evidence/capture.py) records the original GitHub event PR head/base, checked-out commit and tree, event SHA, workflow source identity and requested tracked configuration paths/digests. It explicitly distinguishes PR head from synthetic merge checkout; never retains the raw event, environment or config content. The collector can ingest this receipt as producer-reported diagnostic evidence; effective configuration, resolved plan and reasons must come from the CI owner. [Tests](../tests/test_capture.py) verify exact identity, dirty configuration rejection and data minimization.

## Receipt ingestion

[receipt.py](../src/cad_reference_run_evidence/receipt.py) validates a unique attempt-named artifact against GitHub run metadata, the API digest and a bounded single JSON member. No extraction or execution. Original event and requested configuration remain producer-reported, not independently verified qualification evidence. The collector stores them in producer-receipt.json and configuration.json, retaining explicit missing effective configuration and historical verification fields. Missing, rejected and unavailable receipts do not erase the run record. Pilot uses the existing run-evidence receipt owner suffix; full multi-job collection and provenance verification remain open.

## Actual host-plan ingestion

[host_plan.py](../src/cad_reference_run_evidence/host_plan.py) ingests the CI owner's attempt-named host plan artifact using the same bounded archive/digest transport as the original event receipt. Validate owner, source, paths, project inventory, decision and effective-configuration consistency, matrix and digest. Populate configuration.json, plan.json, decisions.json and planning time in timing.json without rerunning planning. Values are diagnostic producer reports, not acceptance. Full repository coverage and actual task results remain explicitly missing. The first pilot supports exact head checkouts only and one host-plan owner.

## Append-only archive mechanics

[archive.py](../src/cad_reference_run_evidence/archive.py) uses the existing CBPF evidence publisher's alternate Git index and commit-tree pattern. The pilot operates only on a local bare Git repository; it validates the complete record file inventory and hashes, indexes canonical repository/run/attempt identities in index.json and appends runs/<display-name>/ without replacing prior entries. Exact repeats are no-ops; differing bytes for an existing identity fail. The ref update uses compare-and-swap with bounded retry on concurrent movement. No remote push, public leakage approval, recovery receipt implementation or automatic event collection yet. [Archive tests](../tests/test_archive.py) exercise actual Git objects, a competing writer and historical preservation. The small index is bounded at 8 MiB for the pilot; scale and retention are acceptance measurements, not assumed capacity.

## Remote publication pilot

[publish.py](../src/cad_reference_run_evidence/publish.py) wraps the local archive with the existing CBPF exact Git lease pattern. Fetch current LOG ref, append a validated record in a disposable bare checkout, push the direct child with an exact lease; retry only on observed target movement. Unit tests use a real file-based Git remote. The public pilot generates a separate API-observed metadata-only record, excluding producer text, branch names, full config and raw logs. GitHub writes are restricted to own repository, main workflow_run context and CI target; stable workflow event binding and public field audit must be qualified before activation. No automatic workflow has been enabled yet.

Live pilot status: local Git archive and file-based remote lease tests passed; the generated LOG ref in the test repository has an empty index. Default-branch LOG workflow is proposed in test PR #6 with read-only permissions. Actual workflow_run delivery and remote GitHub write have not been qualified. The public projection intentionally does not include producer configuration, full plan or raw bytes.

Completion pilot hardening: validate the actual workflow_run delivery even in read-only mode, and verify the checked-out collector Git revision against the reviewed pin. Normalize public timestamps to UTC or null. If the completed run is identified but job inventory retrieval fails, retain a partial run with explicit missing inventory instead of losing the entire record. These are unit-qualified behaviors until the default-branch workflow is activated.

## Job diagnostics

[job_results.py](../src/cad_reference_run_evidence/job_results.py) reuses the bounded artifact inventory, ZIP digest and retrieval layer. It accepts exactly the three plan JSON members and one task-result JSON member per attempt/task, with strict schema and source/plan/task binding. It separates GitHub-observed execution/skip step outcomes from producer results and monotonic spans. Missing or rejected receipts never replace the actual workflow conclusion. Use --collect-job only for read-only diagnostics; --publish cannot be combined with it. See [Jobs](../../../docs/dhf/architecture/jobs.md).

## Separate public and diagnostic projections

Issue #20: collect exact-attempt API metadata once. Derive a separate deep copy for bounded producer Job ingestion; retain that diagnostic copy only in the Actions artifact. The `--publish --collect-job` combination stages the API-only metadata in a distinct temporary directory and passes only that projection to the existing lease-protected archive. Rejected producer diagnostics do not contaminate the public record. The public archive excludes producer Job data, raw logs and arbitrary branch text. Existing read-only collection remains compatible. Trusted completion-event binding, pin verification, exact LOG ref and bounded retry remain mandatory. Real remote writes are not enabled in the reference repository by this change.
