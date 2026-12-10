# Plan

Owner priority: consolidate executable reference before adding features. Issue #11 integrates the five candidate tracks. No production repository changes.

1. Consolidate PRs #2, #4, #6, #8 and #10 and resolve overlapping CI/architecture files.
2. Qualify integrated candidate: dynamic module matrix, required four-scope Hugo fixture, independent snapshot consumer.
3. Owner-approved one-time bootstrap integration to DEV (normal /merge is not installed on default branch). Do not use an agent API merge fallback. Qualify DEV permanently.
4. Promote exact accepted DEV to MAIN, install reviewed integration workflow (disabled until live merge/cleanup acceptance); complete snapshot release authorization and qualify immutable distribution.
5. Qualify automatic read-only LOG collector on test MAIN (test PR #6), then safe permanent LOG writes and raw retention.
6. Complete independent BUILD/DOC/PAGES outputs, verification, actual product adapters, template adoption and migration.

Known gaps: exact-head cleanup and pagination; live merge authorization and dispatch; TEST authorization; complete effective configuration and raw log retention; public producer data leakage; generated-ref protection; Hugo visual acceptance; release publication and automatic snapshot updater. Existing results are bounded candidate evidence, not full lifecycle acceptance.

## Owner priority — 2026-12-10

Initial DEV bootstrap merged and permanent qualification passed (151 tests, run 48581137137). Before MAIN promotion, establish independent test repository `_local_root/` infrastructure with selectable reference branch, default DEV and exact per-run revision. Keep production consumers on published versioned snapshots. Prioritize a consolidated test DEV baseline rather than new functionality.

## Lightweight reference development — owner decision 2026-12-10

Supersedes the previous DEV-promotion sequence for these two repositories. Integrate the already qualified reference baseline and the local policy/documentation update into main through the existing PR #14. Make main the default target in the independent test repository and qualify the exact reference candidate branch before integration. Keep DEV/EXP refs and distributed integrated consumer policies unchanged. Consolidate test PR #4 as the initial MAIN candidate; defer live LOG completion activation separately. Release/snapshot publication and product adoption remain separate gates.
