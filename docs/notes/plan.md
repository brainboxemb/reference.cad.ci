# Development plan

## Next work

1. Extend the verified [common fixture implementation](../dhf/specifications/ci.md#6-initial-implementation-scope) using the existing [consumer planner and executor](../dhf/architecture/ci.md). Use the verified read-only policy review and isolated Python approval-binding pilot; establish the independently authorized durable policy-change route ([approval authority decision](https://github.com/brainboxemb/reference.cad.ci/issues/40)). Use the independently verified controlled hosted EXP permanent-event execution and actual hosted change-evidence check; extend to the trusted PR workflow/runtime boundary. Keep the conservative unchanged-target PR execution pilot isolated until these are verified.
2. Preserve consumer-owned documentation classification and task policies. Connect the verified common change gate, catalog impact, Rust profile/action order and runner-input helpers through product-owned selectors. Preserve CBPF and CBPF Remote scope rules; bind locked environments and actual provisioning without a competing planner.
3. Verify the distributed CI workflow in an isolated consumer, including actual GitHub PR lifecycle and cancellation behavior; controlled hosted permanent completion and supersession are independently verified, not the general distributed workflow or full process-tree cleanup. Consume the independently verified plan and completed evidence without treating receipt consistency as trusted acceptance. Keep the existing local Scenario suite as the fast test path.
4. Implement product-specific build and verification interfaces for the library, CAD catalog and tool. Verify actual SolidCraft and tool execution in isolated fixtures.
5. Implement independent BUILD, DOC and PAGES publication. Verify scope isolation, failed candidate handling and preservation of accepted outputs. Do not duplicate source documentation.
6. Establish the reviewed collector revision and current completed-run LOG behavior. Raw-log retention requires an explicit decision. Do not add historical scanning or recovery.
7. Publish the first tested versioned reference snapshot and implement the consumer update action.
8. Verify live merge and cleanup in isolated fixtures before production adoption.

## Constraints

Use issue branches targeting MAIN for reference development. Squash-integrate verified in-scope changes under the standing owner authorization in AGENTS.md; verify permanent MAIN. No DEV development lane. The independent test repository selects a branch and resolves one exact revision per run. Product consumers use tested, published versions. No production adoption or new publication permissions until verified and approved.

See [CI architecture](../dhf/architecture/ci.md), [output architecture](../dhf/architecture/outputs.md), and [distribution](../dhf/architecture/distribution.md) for the design. Previous decisions and Test Results remain in issues, PRs and [change records](../dhf/changes/README.md).
