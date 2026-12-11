# Development plan

## Next work

1. Complete [CI-01 through CI-05](../dhf/specifications/ci.md): branch-route eligibility, consumer-owned documentation classification, required versus requested scope, and product work selection. Review the initial hosted fixture scope, including the durable required host checks versus explicit Jobs, before allowing event-derived scope to control execution. Use the existing [event/change and module selection entrypoints](../dhf/architecture/ci.md) and independent Scenarios; do not add a competing planner.
2. Connect the verified event, module and project decisions to normal consumer CI in an isolated consumer. Establish expected full, focused, excluded and rejected behavior before changing the workflow.
3. Verify the distributed CI workflow in an isolated consumer, including actual GitHub completion and cancellation behavior. Keep the existing local Scenario suite as the fast test path.
4. Implement product-specific build and verification interfaces for the library, CAD catalog and tool. Verify actual SolidCraft and tool execution in isolated fixtures.
5. Implement independent BUILD, DOC and PAGES publication. Verify scope isolation, failed candidate handling and preservation of accepted outputs. Do not duplicate source documentation.
6. Establish the reviewed collector revision and current completed-run LOG behavior. Raw-log retention requires an explicit decision. Do not add historical scanning or recovery.
7. Publish the first tested versioned reference snapshot and implement the consumer update action.
8. Verify live merge and cleanup in isolated fixtures before production adoption.

## Constraints

Use issue branches targeting main for reference development. Integrate only with exact-candidate tests and explicit owner authorization. The independent test repository selects a branch and resolves one exact revision per run. Product consumers use tested, published versions. No production adoption or new publication permissions until verified and approved.

See [CI architecture](../dhf/architecture/ci.md), [output architecture](../dhf/architecture/outputs.md), and [distribution](../dhf/architecture/distribution.md) for the design. Previous decisions and Test Results remain in issues, PRs and [change records](../dhf/changes/README.md).
