# Development plan

## Next work

1. Complete the remaining [CI-01 through CI-05 and CI-08 behavior](../dhf/specifications/ci.md#6-initial-implementation-scope) using the existing [consumer planner](../dhf/architecture/ci.md). Review the fixture scope and trusted authorization of durable policy changes before an integrated plan controls acceptance. Preserve consumer-owned documentation classification and task policies; do not add a competing planner.
2. Bind execution to the verified consumer plan in an isolated consumer. Verify exact selected work, exclusions, failure outcomes, rejection of altered plans and unauthorized reductions of required scope, and one compatible setup before activating the hosted workflow.
3. Verify the distributed CI workflow in an isolated consumer, including actual GitHub completion and cancellation behavior. Keep the existing local Scenario suite as the fast test path.
4. Implement product-specific build and verification interfaces for the library, CAD catalog and tool. Verify actual SolidCraft and tool execution in isolated fixtures.
5. Implement independent BUILD, DOC and PAGES publication. Verify scope isolation, failed candidate handling and preservation of accepted outputs. Do not duplicate source documentation.
6. Establish the reviewed collector revision and current completed-run LOG behavior. Raw-log retention requires an explicit decision. Do not add historical scanning or recovery.
7. Publish the first tested versioned reference snapshot and implement the consumer update action.
8. Verify live merge and cleanup in isolated fixtures before production adoption.

## Constraints

Use issue branches targeting main for reference development. Integrate only with exact-candidate tests and explicit owner authorization. The independent test repository selects a branch and resolves one exact revision per run. Product consumers use tested, published versions. No production adoption or new publication permissions until verified and approved.

See [CI architecture](../dhf/architecture/ci.md), [output architecture](../dhf/architecture/outputs.md), and [distribution](../dhf/architecture/distribution.md) for the design. Previous decisions and Test Results remain in issues, PRs and [change records](../dhf/changes/README.md).
