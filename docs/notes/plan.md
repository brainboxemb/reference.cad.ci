# Current status and development plan

## Current baseline

Both reference repositories use issue-to-main PRs, independent local tooling and normal engineering terminology. The test repository selects a reference branch (default main) and resolves one exact revision per run. Product consumers will use published versioned snapshots.

| Component | Status |
|---|---|
| Reference MAIN initial CI Build | Passed: [48585746922](https://github.com/brainboxemb/reference.cad.ci/actions/runs/48585746922) |
| Independent tests against reference MAIN | Passed: [48585830364](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48585830364) |
| Test repository MAIN | Initial merge complete; [CI Build 48586243567](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48586243567) exposed a historical PR association test failure; [test PR #8](https://github.com/brainboxemb/reference.cad.ci.test/pull/8) corrects the test |
| CI module discovery and library/tool fixtures | Implemented and tested |
| CAD fixture | Model source and expected geometry present; engine execution not tested |
| Snapshot assembly and installation | Implemented and tested on unpublished candidates; no official release |
| Merge and cleanup policy | Implemented with Unit Tests; live writes not enabled |
| Run evidence | Automatic public metadata LOG active in the test repository; separate own CI and minimal fixture scopes verified (test PR #13). Detailed Job diagnostics remain artifacts. |
| Hugo | Four scope fixtures built and checked; human documentation website not published |
| BUILD, DOC, PAGES publication | Architecture defined; complete publication not implemented |

## Next work

1. Make documentation easy to read from the repository and publish the maintained documentation sources using the existing Hugo style. Keep source and rendered website in sync; avoid duplicated architecture text.
2. Verify LOG health and bounded recovery planning (#24); qualify trusted recovery separately.
3. Retain verified diagnostic references and separate performance summaries (#25); define explicit raw log retention policy. Consolidate consumer CI scheduling (#19) before adoption.
4. Complete BUILD, DOC and PAGES publication independently, then exercise actual CAD and tool adapters.
5. Publish the first tested versioned reference snapshot and implement the consumer update action.
6. Exercise live merge and cleanup in isolated fixtures; test exact-head cleanup, pagination and authorization. Adopt in product repositories only after successful Integration Tests.

## Constraints

Keep the lightweight reference development process distinct from integrated consumer policies. No direct source pushes to main. Preserve historical evidence and explicit owner-authorized integration. Known unresolved items include TEST authorization, effective configuration coverage, raw log retention, publication concurrency, and Hugo visual checks. Use PR Checks, CI Build, Test Plan, Test Results, Test Report, Unit Tests, Integration Tests and Verification.

Earlier development decisions are preserved in [change history](../dhf/changes/README.md) and [Git history](https://github.com/brainboxemb/reference.cad.ci/commits/main/).
