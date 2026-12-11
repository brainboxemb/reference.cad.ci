# CI architecture

See the [CI functional requirements](../specifications/ci.md) for the consumer inventory and proposed behavior to preserve. Review the requirements before extending event and work selection.

## Responsibilities

| Component | Responsibility |
| --- | --- |
| `ci.yml` | Repository policy and project configuration |
| `build.yml` | Select work allowed by the policy |
| [CI module](../../../modules/ci/README.md) | Discover modules and projects, resolve plans and execute tests |
| [Run evidence](run-evidence.md) | Record completed runs and their results |
| [Merge and cleanup](merge-policy.md) | Integrate approved changes and remove eligible branches |
| [Pages](website.md) | Build and publish documentation |
| [Distribution](distribution.md) | Assemble and install versioned reference files |

## Execution

```mermaid
flowchart LR
    A[CI trigger] --> B[Resolve configuration and plan]
    B --> C[Execute selected tests]
    C --> D[Test Results]
    D --> E[Completed run]
    E --> F[LOG]
```

A Job contains the selected tests, source revision, configuration hashes and scheduler. The CI runner executes the tests and records their exit codes. A skipped task starts no process. Independent tasks may run concurrently on one runner. See [Jobs](jobs.md) and [configuration](configuration.md).

## Python entrypoint

`cad_reference_ci.ci.run_job(root, project, job_id, request, output)` is the top-level entrypoint for an explicit Job. The request contains the action, scheduler and selected tasks. The runner calls the Job planning and execution module; the execution module calls the Python test process runner. The same entrypoint can be called from Python or through `python -m cad_reference_ci.ci`.

The explicit Job entrypoint supports the test action. The same Python module also runs all shared-module Unit Tests through `python -m cad_reference_ci.ci --modules`. Module discovery, Job execution and the common test process runner are separate modules. Unsupported Job actions are rejected. Build and publication are not implemented through this entrypoint.

The reference has no Scenario-specific code. An independent test can use Python's `unittest.mock` to replace the external test process call. Ordered mock responses and expected calls belong to the Scenario, not the Job plan. The runner still resolves the real configuration, applies selection, executes the scheduler and writes task results. A failed test or a process-start error fails the task, but other independent selected tasks still run. The same process call is used for shared-module tests. Real-process tests remain separate from mocked-process tests.

## Event and change evidence

The first planning slice is a read-only source comparison, callable as `cad_reference_ci.ci.plan_changes(root, event_name, event, *, event_sha, repository_id, source_ref)`. The caller supplies GitHub event metadata and the expected repository ID from the trusted workflow context; the event payload is not a configuration file. The same read-only action is available as `python -m cad_reference_ci.ci --plan-changes` (optionally `--root`). It reads `GITHUB_EVENT_PATH`, `GITHUB_EVENT_NAME`, `GITHUB_SHA`, `GITHUB_REPOSITORY_ID` and `GITHUB_REF`, prints the JSON evidence and exits. Missing/invalid context or conflicting execution arguments are rejected. The hosted event file is bounded to 16 MiB, as for the existing receipt reader. This function does not authorize a branch route, run a test, publish a result or select a product profile. The independent acceptance workflow checks this read-only CLI with its real GitHub event and complete source history using the installed reference. This checks actual hosted change evidence, not the integrated consumer route or trusted product execution.

The CI module validates the checkout SHA, repository ID, branch names and event-specific source identities before deriving changed paths. The normalized result records the event/action, repository and source repository IDs, source and target branch, PR draft state, event SHA, tested checkout SHA, comparison base/head, paths and reason. Only these allowlisted values are retained; the original event is not returned. Compare against Git objects in the requested repository root, not against a moving branch. The root must be a Git checkout root.

| Input | Comparison |
| --- | --- |
| PR with head checkout | Verify the exact event head; use the unique merge base of the declared PR base and tested head, then diff that merge base against the head. |
| PR with synthetic merge checkout | Verify the event SHA and the exact two ordered parent headers (base, head) in the actual commit object, then compare the base to the tested merge commit. A shallow checkout can validate the parents even when the comparison tree is unavailable. |
| Push | Verify event ref and after SHA match the expected ref and checkout. Compare before to after only if before is a valid, available ancestor. |
| Manual branch dispatch | Verify exact checkout and matching branch ref. No comparison supplied; report unavailable paths. |

A malformed identity, unsupported event, repository mismatch or inconsistent PR merge checkout is rejected. Missing comparison history, ambiguous merge base, non-ancestor push or a failed diff produces `changed_paths: null`, with a reason; a verified empty diff produces `[]`. Use NUL-separated paths with rename detection disabled so removed/added paths and deletions remain visible. Explicitly include tracked gitlink changes even if the repository has diff.ignoreSubmodules enabled. Read actual Git objects, without replacement refs. Invalid/unrepresentable repository-relative paths are rejected rather than silently omitted. Verify that HEAD did not change during resolution. No network fetch, process execution other than Git, output writes or product setup is permitted.

For consumers that distinguish file types and changes, explicitly request `change_entries=True` (CLI: `--plan-changes --change-entries`). The same Git comparison returns sorted `change_entries` records (`path`, `status`, `old_mode`, `new_mode`) and derives changed paths from them. Compare commits with full object IDs and no rename detection; preserve additions, deletions, modifications, type changes, executable modes, symlinks and gitlinks. Unknown or malformed entries fail rather than being interpreted as harmless. Unavailable comparisons retain null entries, verified empty comparisons return an empty list. Optional Draft comparison uses the same representation. This is evidence, not a documentation-only classifier. The default path-only API remains unchanged.

Complete PR comparison is always retained in the main evidence fields. When the caller explicitly requests `draft_feedback=True` (CLI: `--plan-changes --draft-feedback`), a verified draft PR may also return `draft_comparison` with its comparison base/head, changed paths and reason. Only a synchronize event with an available previous head commit can supply incremental paths: compare that exact previous commit with the event head, not the synthetic merge. A missing/invalid/unavailable previous commit or a different draft action leaves the additional paths unavailable; the complete evidence is still retained. A Ready or non-PR request for draft feedback is rejected. This action never chooses incremental scope or classifies Markdown as documentation; the consumer's required-scope and classification policy must make that decision. The baseline interface without the optional request is unchanged. Route validation, dirty-tree/configuration validation for actual execution, and required-scope selection remain separate gates. The existing explicit host-test and Job interfaces and their evidence formats are unchanged.

## Integrated consumer planning

The read-only `cad_reference_ci.ci.plan_consumer(root, event_name, event, *, event_sha, repository_id, source_ref)` combines the existing change, branch-route, module and required host-check decisions for the initial integrated fixture. The CLI equivalent is `python -m cad_reference_ci.ci --plan-consumer`; it reads the same trusted hosted environment as `--plan-changes`. With no output option it prints the plan as before. With `--output <new-external-plan.json>` it retains the exact plan instead; no stdout JSON or checkout mutation. The output must be a new regular file outside the checkout, and planning must finish successfully before writing it. This full-snapshot action requires the installed CI and merge-policy modules on the Python import path. The earlier CI-only actions remain independently usable.

1. Resolve exact event and complete change evidence.
2. Check the existing [integrated branch routes](merge-policy.md), using the merge-policy owner rather than another route table. Reject foreign, generated, unsupported and forbidden routes before project/module discovery or provisioning. The reference-local issue-to-main route is a separate policy.
3. Require a clean Git checkout at the observed SHA before and after planning. The initial integrated policy uses the existing main/dev/exp roles. An explicitly declared root branches mapping must use those roles; its temporary prefixes may further restrict, but never expand, allowed PR routes.
4. Bind the actual committed root ci.yml, every declared project ci.yml/build.yml and each discovered module ci.yml/pyproject.toml to their exact tracked regular-file bytes. Include excluded owners. Compare the discovered module configuration inventory to the committed tree; missing tracked metadata or ignored/untracked metadata cannot change selection. Reject symlink, missing, oversized or mismatching configuration. Reuse the discovered roots/modules during planning and recheck configuration hashes and checkout identity before returning.
5. Select affected scope for a temporary Draft PR and full scope for Ready, permanent branch integration, push and manual dispatch, including a Draft promotion. Missing comparisons conservatively expand affected scope. This is the initial fixture host-check policy, not a universal product rule.
6. Compose the module and required host-check plans. Full scope is unchanged. For affected scope with verified changed paths, route each path using the declared project roots and shared module inventory. Preserve the complete source comparison and record the per-path impact decisions; use these only to avoid unrelated ordinary checks. Keep required/requested work separate.

Return a schema-1 `consumer-plan` with the original evidence plus the validated event ref (`source.event_ref`), accepted route, scope and reason, both selected/excluded plans, configuration path-to-SHA-256 mapping and `plan_sha256` over the complete canonical plan without the digest field (the existing Job digest convention). No elapsed time enters the digest. `cad_reference_ci.ci.verify_consumer_plan` accepts a retained plan and separately supplied trusted event inputs; validate the digest and recompute the entire plan, including configuration and source identity. A recalculated digest on a weakened plan does not authorize it. The action does not use optional Draft incremental evidence to weaken required work, does not classify documentation, and does not start a product process or write a plan file. A successful planning result is not successful test execution, merge authorization, or permission to publish. The isolated execution pilot below binds ordinary fixture execution to this plan. Product dependency/environment binding and authorization of changes to durable policy remain subsequent work; do not activate the hosted workflow yet.

## PR policy verification before execution

Candidate planning remains read-only and can describe a proposed configuration change. Before the isolated PR execution pilot, the trusted caller supplies the original PR event and exact checkout identity to `verify_consumer_policy`. This first recomputes the retained plan, then compares durable configuration with the exact event target commit, not the merge base, a moving branch or a candidate-provided baseline. Only PR events are supported by this gate. A missing target commit rejects execution even if planning could conservatively expand scope.

Use the same read-only comparison for policy review and the unchanged-policy gate. `review_consumer_policy` first verifies the retained candidate plan against the independently supplied PR event. Read the exact target root ci.yml from its committed regular blob, using the existing root declaration rules and bounded configuration parser; do not check out or execute the target. Enumerate the target's declared project ci.yml paths and its direct shared-module ci.yml/pyproject.toml inventory. Use the candidate plan's exact committed configuration inventory on the candidate side. Exclude ordinary build.yml requests. Compare the union of **declared** durable paths, with no assumption that the candidate declares the same owners: removal of a project or module root from the declared inventory is visible even if the old files still exist in the candidate tree. Invalid or missing required target metadata rejects review; an invalid candidate plan cannot be reviewed by this action.

Return a schema-1 `consumer-policy-review` with repository ID, event ref, source/head and tested checkout SHA, exact target SHA, candidate plan digest, sorted path records (target and candidate regular blob SHA and Git mode, or null where not declared), status per path (unchanged, added, removed, modified), and an overall unchanged boolean. Do not copy configuration contents or authorize changes. The CLI `--review-consumer-policy --request <retained-plan.json>` prints this report without output files or product work. An unchanged report does not mean tests passed. The ordinary `verify_consumer_policy` gate rejects any non-unchanged record and retains its existing target SHA, plan digest and verified paths receipt.

This is deliberately conservative: even a legitimate durable configuration addition or comment change requires a separately reviewed policy-change path, not an ordinary pilot execution. The review report enables precise human inspection of the proposed change but is not an approval record or a candidate-controlled bypass. Any future authorization must originate outside the candidate, bind the exact event/target/head/tested tree and reviewed policy change, expire on a changed revision, and retain separate evidence of required execution. The actor/permission source and workflow for that authorization require owner review. The caller must be trusted; candidate Python must not be used as a security boundary in a privileged workflow. Authorized PR policy changes remain open. The permanent-event fixture path below is separate from PR policy approval.

## Permanent branch execution

For an independently supplied push or workflow_dispatch event on main, dev or exp, revalidate the retained plan with the existing source and route checks. Execute full fixture scope, regardless of unavailable/empty change evidence or stale branch-local requests. The exact event checkout is the source of durable configuration; there is no PR target. Retain the same policy receipt fields (target_sha is null, plan digest and verified durable paths) plus `basis: permanent-event` and `source_sha` equal to the exact tested checkout. The result and per-owner identities retain a null policy_target_sha; their source_sha and plan digest bind the permanent event. Do not compare with a moving ref or use the push before SHA as a policy baseline. The PR review API remains PR-only and PR execution still requires unchanged target policy. The same executor and completed-result verifier handle the permanent event. Invalid route, altered plan, mismatched source/event or non-full selection rejects before setup. This fixture path assumes the caller supplies trusted event context; it does not authorize branch updates, certify prior approval, allow PR relabeling, or activate production workflow execution.

## Isolated plan-bound execution

The Python entrypoint `run_consumer(root, plan, event_name, event, *, event_sha, repository_id, source_ref, output)` executes a retained plan only after the applicable PR or permanent-event policy verification. Planning uses the existing module and project discovery to resolve the included owner IDs to their local source and test roots and the selected modules' combined dependency request. The retained plan has an `execution` mapping with `scheduler: local`, `fail_fast: false`, `dependencies` (ordered unique requirement strings), and `checks` (ordered selected subject, cwd, source, tests and requires; paths relative to the checkout, "." denotes the checkout cwd). This records the actual requested setup and executable owners before starting work. No extra task registry or scheduler is introduced. Verification recomputes these fields from committed configuration; an altered path, dependency, order or scheduler cannot pass even with a recalculated digest. Execute the retained paths and dependency request, not another discovery or selection. Check containment, existence and test-file presence before setup. Use the existing unittest invocation. For this single-runner fixture the execution mapping also records `runtime`: observed Python implementation, version, interpreter cache tag, platform and machine. Recompute that observation during plan verification and around setup/execution. A different observed runtime rejects the plan; this is intentionally a same-runner handoff, not cross-platform scheduling. Setup and the completed result retain the observed runtime and result verification compares it with the plan. This does not resolve or lock transitive dependencies, attest interpreter binaries or the host environment, or authorize candidate package installation.

Require a fresh output directory outside the checkout. The isolated pilot also requires a fresh checkout without ignored files or index entries marked assume-unchanged or skip-worktree. Recheck that state around setup and selected processes; ordinary clean status alone is insufficient. Suppress Python bytecode writes in the trusted caller. This restriction is for the isolated pilot, not a policy for normal workspaces with generated outputs. Retain the exact plan and policy verification receipt before product work. Install the selected shared modules' combined declared dependencies once (skip if none). A selected module with a nonempty dependency request has `requires: [module-setup]`; modules without declared dependencies and ordinary fixture host checks have `requires: []`. A failed combined setup blocks only checks requiring it; dependency-free modules and ordinary host checks still execute, and the aggregate result fails. The plan binds these prerequisites before execution. This is the fixed setup dependency of the Python fixture, not a configurable product dependency graph or proof that undeclared imports are absent. Execute selected module checks then selected project host checks sequentially on one runner, with the module checkout root or product root as cwd. Excluded checks start no process. An ordinary failing subprocess or start error records failure and does not stop independent checks. The isolated fixture plan also binds `timeouts: {setup_seconds: 180, check_seconds: 120}`; these are conservative per-process watchdogs for this Python pilot, not developer-feedback budgets or product timeout policy. The runner passes the retained limit to the existing subprocess invocation. On `subprocess.TimeoutExpired`, record failure, null exit code, `PROCESS_TIMEOUT` and measured elapsed time; a timed-out setup blocks only its dependent checks and independent work continues. The verifier accepts this precise failure outcome only for attempted work. Existing standalone and explicit Job interfaces are unchanged. Standard Python subprocess timeout kills/waits for its direct child, not necessarily every descendant; complete process-tree cancellation and hosted cancellation remain separate requirements. Do not interpret absence of test files as passing tests.

Retain a separate receipt for every selected or excluded owner, with subject, selection reason, status (success/failure/skipped/blocked), exit code or null, elapsed time, tested checkout SHA, plan digest and policy target SHA. Record setup separately. Recheck checkout and configuration identity around setup and selected processes; a source/configuration integrity error stops the batch without a completed summary. Before writing the completed result, verify that the retained plan, policy, setup and owner receipts still have their original exact bytes and that no unexpected or symlinked output file exists. Missing, changed or extra evidence stops completion. The final result references each receipt, retains an `evidence` inventory mapping every preceding evidence file to its byte count and SHA-256, counts selected checks, and records aggregate conclusion and elapsed time. Only successful selected checks and skipped exclusions with no setup failure yield success; an empty selection explicitly records zero selected checks. Never overwrite an earlier run. Interruption before completion leaves partial receipts, not an accepted completed result.

The same isolated pilot is callable as `python -m cad_reference_ci.ci --run-consumer --request <retained-plan.json> --output <external-directory>`. Read the same independently supplied hosted environment as planning, with a bounded JSON plan input. Return zero only for a completed successful result, nonzero for failed work or invalid context. The result file is authoritative; subprocess output may also appear in the CLI log. For the isolated CLI handoff, invoke the installed CI and merge-policy modules from a trusted directory outside the candidate, using absolute trusted import paths and Python safe-path (`-P`). Retain the plan in that external directory and pass it to the separate execution invocation. The candidate must be data, not the import location of the planner or policy gate. The fixture verifies this using tracked shadow modules in the candidate checkout. This invocation does not isolate candidate test subprocesses or attest the caller, interpreter, environment, filesystem or GitHub workflow; actual untrusted execution requires a separately controlled runner with read-only permissions. The CLI is not wired to a hosted workflow. It does not prove a trusted workflow/runtime, complete test integrity or cancellation/LOG integration; no publication or merge authority follows from its result. The ordinary module, host and explicit Job interfaces are unchanged.

`verify_consumer_result(root, plan, event_name, event, *, event_sha, repository_id, source_ref, output)` (CLI `--verify-consumer-result --request <independent-plan.json> --evidence <completed-directory>`) independently revalidates the plan and unchanged-target policy against the same source checkout and observed runtime, then reads the completed result and the exact expected files. Reject missing, extra, symlinked, malformed or oversized evidence, changed bytes, mismatched retained plan/policy, invalid identity, selection, prerequisite-dependent status, exit code or timing, and inconsistent aggregate conclusion. The CLI returns zero for a structurally consistent completed result, even if its recorded conclusion is failure; verification is not another execution. Use exact owner paths from the verified plan, not untrusted receipt paths. This detects inconsistent or damaged producer records; coherent fabrication of producer evidence is not detectable from these hashes alone. It does not attest execution, authorize integration, or import records into LOG.

## Affected-scope ownership routing

This initial fixture policy distinguishes known product ownership from a shared module test-only change. It is not a general documentation classifier or a CAD/Rust dependency resolver.

| Path | Shared module checks | Ordinary host checks |
| --- | --- | --- |
| Within a declared product root (standalone: a declared product subroot, not a shared infrastructure root) | Only matching direct owners/watches; no unrelated module expansion | Affected product owner |
| Within a known module's tests directory, all matching module owners/watches self-impact | Matching modules | No host impact from this path |
| Module source/config/dependency, full-impact module test, root policy or unknown path | Existing conservative module selection | Existing conservative project selection |

A module watch is applied even to a known product path. Unknown paths or unavailable comparison are never treated as known product or test-only. A changed path at the tests directory itself is not a test descendant. For mixed changes combine all routed paths, preserving deletions and both sides of renames. Full required scope ignores routing and still selects every required check. A matching branch-local host request may add work even when no host path is affected.

The integrated plan records `impact` as a list of path/reason records for affected scope with verified paths, otherwise null. `source.changed_paths` remains complete; `host_checks.changed_paths` records the filtered input. The existing independently callable module and host selectors retain their conservative defaults.

## Module ownership selection

The read-only entrypoint `cad_reference_ci.ci.plan_modules(root, changed=None)` resolves the existing shared module inventory and returns the selected module IDs in `include` and one selection decision per module. The caller supplies paths permitted by its scope policy, normally from the verified change evidence. No dependency installation or test process starts.

Use the existing module-local `ci.yml`: a module watches its own directory and any declared repository-relative watch patterns; apply case-sensitive matching as in the CBPF module selector. Several explicitly matching watches may select several owners. Invalid watch paths and unknown explicit module IDs are rejected.

| Changed paths | Required module selection |
| --- | --- |
| Unavailable or explicit full (`None`) | All modules, FULL_REQUESTED |
| Verified empty list | None, MODULE_UNCHANGED |
| Owner-local change | Matching owners, MODULE_CHANGED |
| Explicit watch match | Matching owners, WATCH_MATCH |
| Any matching owner with impact full | All modules, FULL_IMPACT |
| Any unowned path | All modules, UNOWNED_CHANGE |

For a mixture of paths use the union; unowned changes take precedence over full-impact expansion, then direct ownership over explicit watch for the same module. Results retain deterministic discovery order. The existing `module_checks.plan(repo)` still provides the full matrix and `run_modules` still executes all modules by default. This is a selection primitive, not hosted event authorization. Product scope and dependency expansion remain separate; do not use this primitive to skip mandatory acceptance or treat documentation as inert without product policy.

## Required host-check scope

The read-only `cad_reference_ci.ci.plan_host_checks(root, *, branch, scope, changed=None)` resolves required and explicitly requested ordinary Python host checks. This is the initial consumer fixture policy, not the general policy for CAD or Rust. The caller must supply the already authorized source branch and scope (`full` or `affected`); this interface does not authorize an event or choose its scope.

Each product's existing ci.yml execution mapping declares `host_tests: true` for required ordinary host tests or `host_tests: false` for an owner without ordinary host tests (including explicit-Job-only and CAD-only owners). This is an explicit boolean, not a task inventory. The new planner rejects a missing declaration, a non-boolean value, or missing configured tests for an enabled owner. Existing explicit host-check and Job entrypoints retain their previous behavior and evidence formats.

| Input | Effective ordinary host checks |
| --- | --- |
| Full scope | Every enabled owner, regardless of build.yml or changed paths |
| Affected scope | Every enabled affected owner; unavailable/shared paths conservatively select all affected owners |
| Matching build.yml branch and requested test | May add an enabled owner outside affected scope; cannot remove a required owner |
| Unbound or different build.yml branch | Record request but do not use it to expand scope |
| Owner with host_tests false | No ordinary host check; its product-specific tasks remain outside this planner |

Return the scope, branch, original changed paths, selected IDs, and a decision per owner containing the durable declaration, impact decision, requested tasks and branch, request status, required/effective booleans and selection reason. Validate configured enabled host-test paths even for excluded owners. No installation, product process, output write or acceptance claim. Do not reuse the existing host-plan evidence schema for this different scope. The existing `--projects` action is unchanged until hosted execution and plan binding are verified.

## Project host tests

The entrypoint `python -m cad_reference_ci.ci --projects --scope test --evidence host-plan.json` runs the configured project host tests on one runner. The caller may supply `--changed` with repository-relative changed paths; without it, select all configured projects. The existing project planner selects work from the project roots and build.yml files, writes its plan before execution, and records the reason for each selection. Only selected projects run. A single-root consumer with an explicit profile uses the same planner, with project ID `default`; it does not read a parent ci.yml. A root without a profile retains legacy behavior and is not selected for product host tests.

Each project writes its existing host-tests.json under its own output directory. A single-root consumer uses `build/<scope>/host-tests.json`; multi-root consumers use `build/<scope>/<project>/host-tests.json`. Generated output and plan files must be outside the tracked product source or ignored by Git. A test failure or process-start error fails that project but does not stop another independent project. The entrypoint returns failure if any selected project fails. An empty selection executes no tests. Invalid configuration or a changed source revision stops execution; it is not an ordinary test failure. This action runs host tests, not CAD builds.

## Reference repository and consumers

The reference repository runs its source tests through its own [local CI module](../../../_local_root/README.md). Its documentation workflow is separate. Neither uses the distributed consumer CI to qualify its own source.

Consumer workflow templates are in [workflows](../../../workflows/). The consumer CI calls the Python entrypoint once. It discovers modules from their ci.yml files, installs their combined dependencies once and executes their tests on one runner. Independent tests continue after a test failure; CI exits unsuccessfully if any fails. A separate Pages workflow builds the four website fixtures. The test repository installs reference files into isolated consumer roots and tests those copies.

Reference PR Checks target main. Consumer workflows retain the main, dev and exp branch model. These are different repository policies.

## Scope and limits

PR Checks use read-only permissions. Test execution and LOG collection are separate. A failed test cannot be reported as a successful test, and a documentation preview cannot deploy a site. Do not put execution scripts in workflow YAML.

The current implementation supports Python test execution and local snapshot installation. CAD engine builds, full output publication, live merge and cleanup, and official releases require further verification. See the [current plan](../../notes/plan.md) for status.
