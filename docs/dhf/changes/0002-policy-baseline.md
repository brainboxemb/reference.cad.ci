# I002 — Existing policy baseline

Status: candidate, issue #1. Import SCPF merge-policy and branch-cleanup including tests unchanged from 92a32a8d08ae7dd50579a19f72edfaf21c3ce5f9. The upstream merge workflow is adapted only to fold its command and add an explicit, default-off opt-in (CAD_ENABLE_MERGE_POLICY). The cleanup workflow is not enabled. The read-only CI test workflow is an initial qualification lane, not the final discovery/selection architecture.

Before acceptance: verify tests, align plan path and branch identity, inspect failure and permissions paths, ensure cleanup cannot delete a recreated/newer branch, verify pagination, event semantics, exact candidate and expected SHA, and prove positive and negative lifecycle cases in the isolated test repository. No production changes. Do not enable the merge workflow variable before these gates pass. Existing module tests are not evidence of live GitHub behavior.
