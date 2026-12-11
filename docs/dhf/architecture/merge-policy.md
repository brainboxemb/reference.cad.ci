# Merge policy and cleanup

## Reference-local development

The owner selected the lightweight MAIN-based model for `reference.cad.ci` and `reference.cad.ci.test` on 2026-12-10 and clarified standing authorization on 2026-12-11. Issue branches target MAIN directly. An agent may squash-integrate verified in-scope changes through the ordinary GitHub PR gate without requesting separate permission per PR. Require successful exact-candidate PR Checks and applicable independent acceptance, then verify permanent MAIN. No DEV development lane, direct source pushes or fallback around a rejected PR gate. EXP may be used for controlled sanity tests. This authorization concerns local engineering work only; it does not activate a new automatic merge workflow or extend to distributed consumer `/merge` authority.

## Distributed consumer policy

Candidate baseline from SCPF. This section applies to distributed integrated consumers and isolated lifecycle fixtures, not to the reference's local development process.

| Source → target | Strategy |
|---|---|
| issue/fix/feature/docs/chore/* → dev or exp | Squash |
| dev → main | Explicit promotion, merge commit |
| dev → exp | Synchronization, merge commit |
| exp → dev | Reviewed integration, merge commit |
| main → dev | Stable synchronization, merge commit |
| release/* → main | Squash, restricted release metadata |
| docs/* → main | Squash, narrow approved governance exception |
| exp → main | Forbidden |
| Unknown, generated or fork source | Reject unless explicitly approved |

The shared Python route eligibility function `route_for_ci` accepts already validated event evidence and applies the same integrated PR branch pairs as `merge_method`. It rejects foreign repositories; push and manual dispatch are limited to permanent branches. An explicit reference-local mode permits issue-to-main PRs and main push/dispatch only for that mode. This is a read-only test route decision: governance/release path constraints, actor authorization, green evidence and merge state still belong to the separate merge gate. Candidate branch metadata cannot grant additional integrated routes.

Owner-authorized /merge checks actor, PR state, branch pair, exact head and required green evidence. No direct API merge or auto-merge fallback. /merge-resolved is restricted to conflicted permanent branch PRs with separate reviewed exact-tree evidence; test before enabling. No shared branch rebase or force push.

Cleanup after merge and authorized /cleanup-branches sweep. Verify exact head identity, merged PR evidence and absence of open work/newer unmerged commits. Squash requires PR evidence, not ancestry alone. Protect main, dev, exp, build and build/*, doc and doc/*, gh-pages, log and log/*, snapshots and declared permanent refs. Never delete fork or unknown branches. Idempotent sweep; report failures and skipped refs. Check GitHub token-trigger semantics. Generated TEST retention is separate.

Source: [SCPF policy](https://github.com/brainboxemb/lib.py.solidcraft.forge/tree/92a32a8d08ae7dd50579a19f72edfaf21c3ce5f9/modules/merge-policy) and [cleanup](https://github.com/brainboxemb/lib.py.solidcraft.forge/tree/92a32a8d08ae7dd50579a19f72edfaf21c3ce5f9/modules/branch-cleanup). Inspect cleanup for exact-head and pagination gaps before activating.

Integrated candidate tightens the central CI conclusion to success only and rejects fork normal merges. Live merge activation is still disabled: exact cleanup, dispatch and authorization acceptance are open.
