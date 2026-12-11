# CI functional requirements

Proposed specification for review. The inventory below is based on the maintained MAIN configurations, workflow source and relevant design/implementation files of the current CAD repositories. It records existing requirements to preserve and proposed common behavior; it is not an approval to change product CI or adopt the reference. The inspection is static, not a live workflow audit. Exact source revisions are linked below. The DEV and EXP comparison in section 2 records additional observations at exact revisions; live workflow behavior and migration acceptance remain unverified.

## 1. Consumer inventory

| Repository | Work selection and execution | Required distinctions |
| --- | --- | --- |
| CBPF library | Active step and required layers in ci.yml; optional branch-matched build.yml selects draft test paths. Static, unit, docs, source integration and primary SolidCraft tests. Module tests and Extended model tests have separate ownership. | Draft feedback is not acceptance. Ready/permanent software checks use the complete active-step scope. Markdown-only changes skip software qualification. Preserve verified exact-source reuse, runtime pinning, immutable accepted step snapshots and independent documentation/history publication. |
| CBPF catalog | Model-local ci.yml defines sources, variants, dependencies and verification groups. Branch-matched build.yml selects models, modules, tasks and verification level. Managed SolidCraft workers build, export and verify models. | Select changed models and downstream dependents. Baseline/full/regression differ. Pin-only update may select regression; unknown changes fall back to full where required. Independent DEV regression/qualification is not publication. MAIN promotion requires complete accepted evidence. EXP isolates one active model. Rolling TEST publication is separately authorized and currently disabled on inspected MAIN. |
| Forge Runtime (Rust) | build.yml selects profile; ci.yml defines actions, prerequisites, profiles, platforms, toolchain, lock, caches and timing budgets. Python buildctl resolves plan and platform work. Cargo, embedded Python and WASM/Wasmtime actions. | Normal PR profile (default fast) differs from required extended integration/release policy. Narrative-only changes skip expensive platform work; narrow CBPF-update scope has explicit rules. Linux/Windows work and secondary profiles may differ. Preserve dependency graph, locked inputs, scoped provisioning/cache and validated promotion reuse. |
| Forge Remote (Rust) | Same profile/action planning pattern; default fast, extended assistant-preview. Product runner owns runtime preparation, Cargo, UI, native CAD, WASM and packaging actions. | GUI/native prerequisites and platform-specific actions; Linux, Windows and macOS where selected. Separate manual/labeled platform build. Preserve runtime pin, lock, cache identity, timeout handling and complete required platform evidence. |
| CBPF Remote (new Rust tool) | MAIN README describes the initial project; DEV already has branch-bound module/task/platform selection, a Python resolver, Cargo execution and prepared-image selection. | Preserve required change-based scope, explicit additions, stable/full runs, independent performance checks and exact planner/runner binding. Do not infer this policy from the older Forge Remote. |

### Source references

| Repository | Inspected sources at exact MAIN revision |
| --- | --- |
| CBPF library | [ci.yml](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/8dc0e4f3a10e11fb5042b7b022aa17e75c62e0d2/ci.yml), [build.yml](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/8dc0e4f3a10e11fb5042b7b022aa17e75c62e0d2/build.yml), [CI](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/8dc0e4f3a10e11fb5042b7b022aa17e75c62e0d2/.github/workflows/ci.yml), [CI design](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/8dc0e4f3a10e11fb5042b7b022aa17e75c62e0d2/docs/dhf/architecture/development.md), [test architecture](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/8dc0e4f3a10e11fb5042b7b022aa17e75c62e0d2/docs/dhf/architecture/testing.md) |
| CBPF catalog | [ci.yml](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/7609a6c68aad20da94857cc529a4ff5b0c760f2f/ci.yml), [build.yml](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/7609a6c68aad20da94857cc529a4ff5b0c760f2f/build.yml), [CI](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/7609a6c68aad20da94857cc529a4ff5b0c760f2f/.github/workflows/ci.yml), [CI manual](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/7609a6c68aad20da94857cc529a4ff5b0c760f2f/docs/ci.md), [selection](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/7609a6c68aad20da94857cc529a4ff5b0c760f2f/modules/ci/src/cad_model_ci/selection.py) |
| Forge Runtime | [ci.yml](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/c946e3f15310a7d1890a2e8d719293e4ef9d8659/ci.yml), [build.yml](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/c946e3f15310a7d1890a2e8d719293e4ef9d8659/build.yml), [CI](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/c946e3f15310a7d1890a2e8d719293e4ef9d8659/.github/workflows/ci.yml), [independent build](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/c946e3f15310a7d1890a2e8d719293e4ef9d8659/.github/workflows/build.yml), [profile and runner planning](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/c946e3f15310a7d1890a2e8d719293e4ef9d8659/modules/ci/src/buildctl/ci_support.py), [change selection](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/c946e3f15310a7d1890a2e8d719293e4ef9d8659/modules/ci/src/buildctl/change_scope.py) |
| Forge Remote | [ci.yml](https://github.com/brainboxemb/tool.cad.forge.remote/blob/6a236ac32bbc6cfce22b17c67fce7bf1191732b3/ci.yml), [build.yml](https://github.com/brainboxemb/tool.cad.forge.remote/blob/6a236ac32bbc6cfce22b17c67fce7bf1191732b3/build.yml), [CI](https://github.com/brainboxemb/tool.cad.forge.remote/blob/6a236ac32bbc6cfce22b17c67fce7bf1191732b3/.github/workflows/ci.yml), [independent build](https://github.com/brainboxemb/tool.cad.forge.remote/blob/6a236ac32bbc6cfce22b17c67fce7bf1191732b3/.github/workflows/build.yml), [profile and runner planning](https://github.com/brainboxemb/tool.cad.forge.remote/blob/6a236ac32bbc6cfce22b17c67fce7bf1191732b3/modules/ci/src/buildctl/ci_support.py), [execution](https://github.com/brainboxemb/tool.cad.forge.remote/blob/6a236ac32bbc6cfce22b17c67fce7bf1191732b3/modules/ci/src/buildctl/runner.py) |
| CBPF Remote | [README](https://github.com/brainboxemb/tool.rs.cbpf.remote/blob/f518327f9cad842d17eb9f49b0be71936ef30b35/README.md) |

## 2. DEV and EXP comparison

This comparison uses the exact MAIN revisions in section 1 and the inspected lane tips below. Ahead/behind counts describe Git history, not the number of unverified changes. A comparison from the merge base is not a complete tree comparison for a diverged lane; the catalog EXP result is also limited to 300 files. The relevant configuration and selection sources were therefore read directly at the lane revisions.

| Repository / lane | Relation to section 1 MAIN | Inspected source and observed behavior |
| --- | --- | --- |
| CBPF library DEV | 1 ahead, 0 behind | [ci.yml](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/eef5711ca9c4fbabf509f3fd089042575a4735ad/ci.yml), [build.yml](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/eef5711ca9c4fbabf509f3fd089042575a4735ad/build.yml), [workflow](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/eef5711ca9c4fbabf509f3fd089042575a4735ad/.github/workflows/ci.yml), [classifier](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/eef5711ca9c4fbabf509f3fd089042575a4735ad/modules/ci/src/forge_dev_ci/classify.py). Same active-step software policy; DEV has a History workflow change. Draft synchronize can classify a verified incremental head diff; Ready and module selection use the complete candidate. The existing build.yml names a different issue branch and must not determine permanent scope. |
| CBPF catalog DEV | 0 ahead, 11 behind | [ci.yml](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/761d853f61b611f89339483569d7bf55b702e864/ci.yml), [build.yml](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/761d853f61b611f89339483569d7bf55b702e864/build.yml), [workflow](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/761d853f61b611f89339483569d7bf55b702e864/.github/workflows/ci.yml). Permanent build and independent impacted DEV qualification are separate. Resolve the actual checkout dependency configuration rather than borrowing a MAIN or EXP pin. |
| CBPF catalog EXP | 86 ahead, 167 behind | [ci.yml](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/6cf99228adae1311e871c209b8901f0963211efc/ci.yml), [build.yml](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/6cf99228adae1311e871c209b8901f0963211efc/build.yml), [selection](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/6cf99228adae1311e871c209b8901f0963211efc/modules/ci/src/cad_model_ci/selection.py), [CI manual](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/blob/6cf99228adae1311e871c209b8901f0963211efc/docs/ci.md). EXP explicitly selects bolted-flange, test/build, full; this is a valid permanent branch-local selection, not a stale temporary request. The CBPF pin is step0121 here, step0128 on the inspected DEV. Keep the experimental active model and output independent. Reconcile this diverged lane before adoption. |
| Forge Runtime DEV | 0 ahead, 25 behind | [ci.yml](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/dbab968bc8585b8cf6a42dfb6933fabbd8b1f797/ci.yml), [workflow](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/dbab968bc8585b8cf6a42dfb6933fabbd8b1f797/.github/workflows/ci.yml), [profile selection](https://github.com/brainboxemb/lib.rs.cad.forge.runtime/blob/dbab968bc8585b8cf6a42dfb6933fabbd8b1f797/modules/ci/src/buildctl/ci_support.py). Default fast, required extended on DEV push or PR to MAIN, with separate narrative and promotion-reuse handling. The extended selection rejects an explicit profile override. |
| Forge Remote DEV | 14 ahead, 3 behind | [ci.yml](https://github.com/brainboxemb/tool.cad.forge.remote/blob/8efdb28c8c1e43ce369e795e1ce95e502bc95a9b/ci.yml), [workflow](https://github.com/brainboxemb/tool.cad.forge.remote/blob/8efdb28c8c1e43ce369e795e1ce95e502bc95a9b/.github/workflows/ci.yml), [profile selection](https://github.com/brainboxemb/tool.cad.forge.remote/blob/8efdb28c8c1e43ce369e795e1ce95e502bc95a9b/modules/ci/src/buildctl/ci_support.py). Default fast, extended assistant-preview; evolving WASM/CAD actions and platform-specific deadlines. DEV pins Runtime independently. The planner, not the shared CI reference, must own the current product action inventory. |
| CBPF Remote DEV | 122 ahead, 0 behind | [ci.yml](https://github.com/brainboxemb/tool.rs.cbpf.remote/blob/1af28dbe9619e48317f3bb0a771f774ce1a91bad/ci.yml), [build.yml](https://github.com/brainboxemb/tool.rs.cbpf.remote/blob/1af28dbe9619e48317f3bb0a771f774ce1a91bad/build.yml), [architecture](https://github.com/brainboxemb/tool.rs.cbpf.remote/blob/1af28dbe9619e48317f3bb0a771f774ce1a91bad/docs/architecture/build-ci.md), [resolver](https://github.com/brainboxemb/tool.rs.cbpf.remote/blob/1af28dbe9619e48317f3bb0a771f774ce1a91bad/modules/ci/src/cbpf_remote_ci/config.py), [event comparison](https://github.com/brainboxemb/tool.rs.cbpf.remote/blob/1af28dbe9619e48317f3bb0a771f774ce1a91bad/modules/ci/src/cbpf_remote_ci/event.py), [workflow](https://github.com/brainboxemb/tool.rs.cbpf.remote/blob/1af28dbe9619e48317f3bb0a771f774ce1a91bad/.github/workflows/ci.yml). Hosted required impact is unioned with a valid temporary branch request. DEV pushes ignore stale temporary selections. Stable promotion and manual hosted full runs include all tasks and both platforms; ordinary unknown impact includes all non-performance product tasks. The workflow binds the plan to runner execution and uses an eligible pinned prepared image or native setup. |

No equivalent current product EXP lane was identified for the other four repositories in the inspected branch listing. These observations do not establish that the six lane tips are qualified or that their policies should be changed. Verify current refs again before consumer adoption.

## 3. Functional requirements

The IDs identify behavior for the independent Test Plan. They do not prescribe a new configuration schema, Python class hierarchy or workflow language. Reuse existing product selectors and executors through their owning interfaces.

| ID | Required behavior | Independent verification |
| --- | --- | --- |
| CI-01 | Resolve an exact source revision and validated repository policy before executing work. Distinguish event, source/target branch, PR state and authorized explicit request. Reject disallowed branch routes before expensive work. | Allowed/denied routes; invalid or missing identity; no process calls on rejection. |
| CI-02 | Derive permitted execution scope from the repository's policy. A focused request must not weaken its required acceptance or permanent scope. A branch-local request must match its intended branch when branch-bound. | Same changes with focused request, required acceptance, permanent event and mismatched branch. |
| CI-03 | Classify changed files. Documentation-only changes must not run software/CAD checks where the repository permits that exclusion. Missing/unknown comparison must not silently skip required checks. Include renamed/deleted paths. | Markdown-only, executable input, mixed change, rename/delete, unavailable diff. |
| CI-04 | Discover configured modules and project/model roots. Select affected owners; shared or ambiguous changes select the required wider scope. Keep independent and overlapping-root validation. | Single/multiple roots, owner-local change, shared change, empty selection, invalid roots. |
| CI-05 | Select the correct product test/build scope: layers and test files for CBPF, model verification groups for catalog, actions/profile for Rust. Keep product inventory and execution logic with the product owner. | Each product selector receives permitted inputs; compare exact selected work and exclusions. |
| CI-06 | Expand prerequisites and affected downstream owners where declared. Never schedule a dependent action before required prerequisites pass. Reject invalid dependencies and cycles. | Dependency chain, shared prerequisite, failed prerequisite, independent work, cycle. |
| CI-07 | Resolve required platforms, runtime/toolchain identities, environment and provisioning from selected work. A platform-specific or GUI task must run in a suitable environment. | Host-only vs CAD vs Rust GUI/WASM; secondary platform; unavailable runtime. |
| CI-08 | Plan once before execution; retain source identity, requested/effective selection, selected and excluded work, prerequisites, required environment and reasons. A plan must be inspectable without building the product. | Exact plan, deterministic selection, dry run starts no product work, changed source rejected. |
| CI-09 | Use one Python CI entrypoint with separate owning modules. GitHub Actions provides event context, permissions and runner environment. Local execution uses the same planning and execution behavior. | Installed entrypoint called locally and from a real isolated workflow; same inputs select same work. |
| CI-10 | Batch short independent tasks and share compatible setup/runtime. Split only for platform, resource, isolation or measured benefit. Parallel scheduling and failure strategy are separate decisions. | Sequential/parallel, one compatible setup, different platform, fail-fast vs continue-on-error. |
| CI-11 | Record actual task outcomes. Independent work continues according to the selected failure strategy; blocked and skipped work never reports success. A required failure, missing result or cancellation cannot produce successful acceptance. | Ordered mock responses, process-start error, prerequisite failure, timeout, cancellation, missing result. |
| CI-12 | Reuse caches only for compatible inputs. Reuse qualification evidence only when explicitly permitted and exact source/tree, scope, dependencies and required results match. Otherwise execute fresh checks. | Exact evidence, focused/stale/incomplete evidence, changed runtime or scope, cache mismatch. |
| CI-13 | Separate test/build completion from publication, release, history and LOG. Read-only PR work cannot write accepted product output. A failed or unauthorized candidate cannot replace accepted output. | Successful/failed/cancelled candidate, permission denial, independent DOC/PAGES refresh, output isolation. See [output requirements](output-infrastructure.md). |
| CI-14 | Produce a final result for all required work and retain actual results with exact identity and measured timing. Distinguish task execution time from runner/setup/wall time. | Aggregate success/failure, excluded work, current completed attempt. See [output requirements](output-infrastructure.md). |
| CI-15 | Keep routine developer feedback short without reducing required coverage. Establish comparable measured budgets by repository and profile rather than forcing long Rust/CAD builds into the minimal fixture budget. | Real execution measurements and comparable baseline; no repeated expensive work without reason. |
| CI-16 | Keep repository integration policy, branch cleanup and immutable release separate from execution. Only authorized, successfully verified candidates may advance accepted source or output. | Read-only denial, exact-head integration, stale candidate, protected refs. See [merge policy](../architecture/merge-policy.md) and [distribution](../architecture/distribution.md). |

## 4. Planning decisions by repository

| Decision | CBPF library | CBPF catalog | Forge Runtime / Remote | CBPF Remote |
| --- | --- | --- | --- | --- |
| Ordinary PR to DEV | Draft may use focused selection; Ready software changes require full active-step checks. | Exact candidate selection under catalog policy. | Normal configured/requested profile; Ready does not automatically mean extended. | Required impact scope plus matching requested tasks and platforms. |
| PR to MAIN | Full active-step checks for software changes and exact promotion policy. | Required full promotion evidence. | Required extended profile or validated reuse; a weaker override is rejected. | All tasks and both platforms in the inspected resolver, including performance. |
| Permanent/integration | MAIN/DEV with full required scope or authorized exact evidence reuse. | DEV/MAIN/EXP according to lane and model policy; separate impacted qualification. | DEV integration and release/promotion policy with required extended profile. | DEV change impact; MAIN product push and manual hosted full run select full scope. |
| Work item | Module, layer, test file, active step. | Module, model, verification group, variant. | Action, prerequisite, profile, platform. | Module, task, platform. |
| Output | Tests, CAD evidence, step snapshot, documentation. | CAD models, exports, verification, previews. | Binaries, test evidence, packages and platform artifacts. | Executable and test/build evidence. |

Do not impose one identical Ready-PR policy or one universal task format on all repositories. Standardize the decision mechanism and results while preserving the explicit consumer policy.

## 5. Initial planning behavior and acceptance cases (CI-01 through CI-05)

The following requirements refine the first five IDs for owner review. They describe the observable planning result, not a Python API or additional YAML schema. Existing configuration formats remain authoritative until a consumer migration is separately approved.

### CI-01 — Event, branch and source validation

- Identify event type/action, source and target branch roles, PR draft state where applicable, repository origin and exact checked-out commit. Record the comparison base/head separately from the tested tree. Do not assume every consumer tests the same GitHub checkout strategy: the CBPF library validates a synthetic PR merge's parents, while the catalog workflow checks out the PR head explicitly.
- Validate the requested route against the applicable repository policy before product setup. A permitted test route does not authorize merge or publication. Reference-local issue-to-MAIN PRs and integrated consumer routes are separate policies.
- Reject identity mismatches, invalid or unsupported events and disallowed routes. Missing comparison history with a valid source identity is a separate condition handled by CI-03; it does not automatically imply a source mismatch.

### CI-02 — Required scope and explicit requests

- Determine the repository's required scope from the event, branch and change policy. Apply only the selection permitted for that event. A request can narrow feedback when the policy permits it, add work where the policy requires a union, or be ignored/rejected where it conflicts with required checks.
- Do not equate Draft, Ready, permanent, promotion or manual full with fixed universal task lists. A normal Rust PR profile differs from a CBPF active-step scope. A catalog EXP selection explicitly bound to EXP is permitted by its own policy.
- Keep requested and effective selection separate. Record absent, mismatched, invalid and superseded requests with their decision reasons. A stale selection must not silently become the selection for another branch.

### CI-03 — Changed paths

- Use an appropriate verified comparison for the decision being made. Preserve both removed and added paths of a rename and include deleted paths. Do not classify on commit messages.
- Use repository-owned classification: CBPF distinguishes Markdown from executable inputs (including YAML under docs); CBPF Remote currently uses documentation roots and selected filenames, with separate configuration/tooling rules. A shared path classifier must not treat all docs directories as inert for every consumer.
- With valid source identity but unavailable change evidence, select the policy's conservative scope or reject the comparison if the repository requires exact diff evidence. Do not turn unavailable evidence into an empty diff. A verified empty diff is distinct from an unavailable diff.

### CI-04 — Ownership and impact

- Discover configured project, module and model roots in the checked-out source. Validate containment, unique IDs and unambiguous ownership before execution. Preserve single-root and multi-root behavior.
- A local change selects its owner and any product-defined affected scope. Shared and unowned executable paths select the required broader scope, not zero work. Apply explicit watch/impact declarations where present. Product-specific exported dependency impact stays with that owner (CI-06 extends the dependency behavior).
- Module-test selection and product-test selection are distinct. A change to a module test does not automatically imply a CAD build or full application build.

### CI-05 — Product work selection

- The owning product resolves its existing inventory: active step/layer/test path; model/variant/verification group; Rust profile/action/platform; or Remote module/task/platform. Do not put product task names or expected counts in the shared CI implementation.
- Return the effective selected and excluded work, required environment intent, and reason for each selection. Preserve the existing mandatory inventory and validation; unknown names and invalid configurations fail rather than disappearing from a plan.
- The initial common planner must be testable without launching product processes. No new task registry, workflow language, cache mechanism or product adapter is required to prove these planning decisions for isolated host-test fixtures.

### Candidate acceptance cases

Use exact input events, changed paths and small fixture inventories in the independent Test Plan after review. The examples below define required observable outcomes; they are not executed Test Results.

| Case | Requirement | Input / condition | Expected planning result |
| --- | --- | --- | --- |
| P01 | CI-01 | Reference-local issue branch to MAIN; exact checkout | Allowed under reference policy; no implied consumer integration rights. |
| P02 | CI-01 | Integrated consumer EXP to MAIN; route forbidden by its policy | Reject before product provisioning or execution. |
| P03 | CI-01 | CBPF library PR merge checkout parents differ from event base/head | Reject the source identity; no product execution. |
| P04 | CI-01, CI-03 | Valid source identity, unavailable push comparison | Follow conservative scope; never report documentation-only on unknown evidence. |
| P05 | CI-02, CI-05 | CBPF library Draft PR, matching valid focused request | Eligible focused test paths and requested layers; feedback only, not Ready acceptance. |
| P06 | CI-02, CI-05 | Same CBPF software candidate becomes Ready or permanent | Entire required active-step scope, regardless of earlier focused selection. Any evidence reuse must pass CI-12. |
| P07 | CI-02 | CBPF library request belongs to a different branch | Not applied as branch-owned focus; preserve existing invalid/unproven request handling. |
| P08 | CI-03 | CBPF library verified README.md-only change | No software qualification; branch/change checks remain required. |
| P09 | CI-03 | CBPF library rename from executable YAML to Markdown, or deletion of executable test | Both rename paths or deleted path considered; software qualification required. |
| P10 | CI-03 | CBPF library Draft synchronize with only Markdown since previous head, but software in full PR | Verified incremental feedback may skip software; Ready assesses complete PR and requires software checks. |
| P11 | CI-04 | Two independent fixture roots, change under one owner | Select that owner only if policy permits focused scope; full scope selects both. |
| P12 | CI-04 | Shared/unowned executable change, or overlapping/escaping roots | Broad required selection for shared/unknown impact; reject invalid ownership configuration. |
| P13 | CI-04, CI-05 | Catalog EXP, valid branch-matched single active owner bolted-flange | Select that model with declared test/build and full verification; no MAIN/DEV replacement authorized. |
| P14 | CI-04, CI-05 | Catalog owner-local verification change versus exported upstream model change | Owner-local verification remains local where allowed; exported change includes affected dependent models under catalog policy. |
| P15 | CI-02, CI-05 | Forge Runtime or Forge Remote ordinary PR to DEV; no override | Configured normal profile (fast in inspected configurations), subject to narrative/impact policy; not automatically extended on Ready. |
| P16 | CI-02, CI-05 | Forge Runtime or Forge Remote DEV push or promotion PR requiring extended; request fast | Required extended scope; reject the weaker override. Do not infer reuse from a green fast run. |
| P17 | CI-02, CI-05 | CBPF Remote temporary PR with transport test-only change and valid request adding build, GUI and Windows | Retain transport, include requested build/GUI and Windows; never replace mandatory transport. |
| P18 | CI-02, CI-05 | CBPF Remote DEV push with old issue build.yml and unknown changed paths | Ignore stale temporary request; required non-performance product tasks and both platforms. |
| P19 | CI-02, CI-05 | CBPF Remote promotion to MAIN or manual hosted full | All configured tasks including performance, both platforms; record full scope and exact identity. |
| P20 | CI-03, CI-05 | CBPF Remote verified DEV documentation-only change with no matching request | No product or module tests; no product runner matrix. |
| P21 | CI-04, CI-05 | CBPF Remote tooling test-only change with no matching request | Module tests, no product tasks; no unnecessary application/CAD build. |
| P22 | CI-05 | Invalid selected task or unsupported profile | Reject invalid effective selection before execution; do not silently drop it. |

For the first independent planning implementation, prioritize P01–P12 and P22 using existing isolated roots and explicit test Jobs. P13–P21 preserve consumer-specific behavior and require the owning selectors or approved representative fixtures before they can be claimed as verified. Every rejection or no-work case must show that product work did not start. Every accepted case must compare the exact selected/excluded work and reason. A green process exit alone is insufficient.

## 6. Initial implementation scope

The reference already has local module tests, project host-test selection and explicit test Jobs with mock and real-process verification. These are building blocks, not proof of the complete requirements above.

Before expanding the runner, review the concrete CI-01 through CI-05 behavior and the candidate acceptance cases in section 5 with the owner, then add the agreed independent Scenarios to the acceptance Test Plan. Then address prerequisite scheduling and product-specific interfaces (CI-06 through CI-12), followed by authorized publication and integration checks. Keep the existing fast local baseline. Do not implement CAD or Rust adapters, new cache schemes, new branch policies or new publication permissions solely because they appear in this inventory.

## 7. Open decisions

- Which existing consumer policies are mandatory for the first reference version, and which remain product-specific extensions?
- Does the first standardization target include Rust profile/action scheduling and the distinct CBPF Remote task/impact policy, or initially only the CBPF library/catalog?
- What triggers required full/extended work in each consumer, including Ready transitions and promotion reuse? Preserve existing rules until explicitly reconciled.
- Which outputs and lifecycle checks must be implemented before the first product adoption? The current LOG scope is one completed attempt; historical scanning and recovery are excluded.

The [CI architecture](../architecture/ci.md) owns implementation design. The independent test repository's Test Plan owns concrete test inputs and expected results after review.
