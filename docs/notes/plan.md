# Plan

Status: I001 bootstrap in progress. No executable reference accepted.
1. I001: repository initialization, baseline inventory and documentation routing.
2. I002: approve repository standard, AGENTS, skills and audit method.
3. I003: reuse CI/build selection; prove positive/negative cases.
4. I004: reuse and qualify merge strategies, conflict recovery and cleanup.
5. I005: evidence, performance and scope isolation.
6. I006: MAIN/TEST/DEV/EXP publication.
7. I007: Hugo visual and accessibility acceptance.
8. I008: full reference acceptance in independent test repository.
9. I009+: qualify templates and migrate three consumers independently.

Open: canonical plan lane (SCPF main vs CBPF dev); TEST authorization/retention; cross-agent skill discovery; reference sharing mechanism; light/integrated profile exceptions. Preserve meta authority. Do not enable mutating workflow until test evidence exists.

## Current priority — issue #9

Hold further product execution expansion. Review independent BUILD/DOC/PAGES/LOG architecture, configuration and run evidence. Owner approved the direction and naming. Prove the smallest read-only collector and output-isolation pilot in the test repository, then qualify trusted writes. Reconcile PRs #2, #4, #6 and #8 before integration. No production changes. Detailed acceptance: ../dhf/verification/output-infrastructure.md.

First slice: run-evidence metadata and naming pilot, then independent live read-only collection. The isolated pilot CI workflow must be reconciled with the dynamic shared module workflow in PR #8, not maintained as a second permanent CI implementation.

Pilot evidence: 22 unit + 5 independent live checks passed. Next infrastructure slices: ingest actual CI plan/config/decision records (original producer receipt ingestion is now qualified), qualify append-only LOG storage and automated completed-run collection, settle safe raw-log retention, then independent BUILD/DOC/PAGES outputs. No product integration expansion or mutating workflows before relevant gates.

Actual host planning artifact ingestion is now qualified as a bounded diagnostic slice. Next: append-only archive mechanics, then trusted completion-event collection and retained task results. Do not enable public LOG publication until trust and data leakage checks pass.

Owner-approved LOG branch initialized in test repository. Local archive and remote lease transport passed. Next gate: integrate reviewed read-only completion collector via authorized source workflow (test PR #6), verify actual completion delivery and identity, then qualify same-repository write with scoped permission. Full producer/raw-log retention and generated-ref protection remain open. No direct source merge.
