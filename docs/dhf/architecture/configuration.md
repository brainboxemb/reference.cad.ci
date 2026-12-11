# Configuration and execution decisions

Status: candidate. Root ci.yml owns durable repository policy. Local build.yml owns explicit work selection; a project-local ci.yml owns product configuration, never repository branch/publication policy. Module ci.yml owns discovery metadata. Existing single-root configurations remain valid. See [output architecture](outputs.md) and [run evidence](run-evidence.md).

## Configuration layers

| Layer | Authority |
|---|---|
| Repository ci.yml | Source branches, generated output policy, project roots, required qualification, pinned dependencies, logging policy |
| Project ci.yml | Product profile, paths and product-specific dependencies/runtime within permitted repository policy |
| Module/model ci.yml | Item ID, ownership, watch paths and supported tasks |
| build.yml | Explicit branch-local work request where permitted: focused feedback, additional work or an approved EXP owner; no inventory or required-scope override |
| GitHub event / authorized input | Exact source, trigger, branch roles, requested mode and authorized scope |
| Resolved plan | Derived immutable record, not another editable configuration |

Resolve one exact source revision; validate schema and paths; determine branch/event eligibility; discover owners; apply authorized selection and dependency expansion; bind required checks and output intent. Record requested and effective values, their source and reason for every override or rejection. Unknown or invalid settings fail closed. Missing selection history falls back to full where required; missing runtime identity cannot be guessed.

```mermaid
flowchart TD
    A[Exact source and event] --> B[Validate repository policy]
    B --> C[Discover project and item owners]
    C --> D{Authorized mode}
    D -->|Permitted branch request| F[Apply valid requested selection]
    D -->|Required scope| G[Complete required checks]
    D -->|Policy-authorized no product work| H[Required non-product checks]
    F --> I[Resolve prerequisites and outputs]
    G --> I
    H --> I
    I --> J[Record effective config and plan]
    J --> K[Schedule independent work]
```

The consumer's required-scope policy determines whether a matching request narrows Draft feedback, adds work or selects the approved experimental owner. Required acceptance cannot be weakened by build.yml. Ready/permanent scope is not a universal profile: see the consumer-specific cases in the [functional requirements](../specifications/ci.md). Docs-only classification is based on actual affected paths and existing approved policy; unknown executable impact must not be classified as docs only. Actual selection reasons are written by CI, not reconstructed by a report.

For the initial Python host-check fixtures, the existing project execution mapping explicitly distinguishes required ordinary host checks from explicit Jobs and other product work:

```yaml
execution:
  host_tests: true
```

The [required host-check planner](ci.md#required-host-check-scope) requires an explicit boolean for every product owner. A matching build.yml branch may add an enabled ordinary host check but cannot remove required work; an unbound or stale request is only recorded. The existing explicit host-check planner continues to use build.yml tasks for compatibility. Neither planner defines a general CAD or Rust policy. The [integrated consumer planner](ci.md#integrated-consumer-planning) implements the initial fixture event-to-scope policy. The controlled EXP trial uses the isolated consumer CLI; the distributed production execution path remains disabled.

## Candidate compact configuration

Illustration only; not an implemented schema or a replacement for existing product settings.

```yaml
schema: 1
branches:
  stable: main
  development: dev
  experimental: exp
generated:
  build_prefix: build
  doc_prefix: doc
  pages_branch: gh-pages
  log_branch: log
roots:
  modules: modules
  output: build
  projects:
    lib: lib
    cad: cad
    tool: tool
logging:
  raw_retention_days: 90
```

The existing roots.output is the local BUILD root; DOC, PAGES and LOG have distinct default staging roots. Whether non-default paths need configuration is an acceptance question, not a reason to expand ci.yml. Scope names derive from policy, not from four manually enumerated workflow matrices. Retention values are limited by GitHub settings and security requirements. Existing generated.build_branch consumers need an explicit migration or compatibility adapter; do not accept ambiguous simultaneous settings.

## Existing Rust profile and platform selection

Forge Runtime and Forge Remote use identical CI and dispatch-profile decisions (pinned source references in the CI functional specification). The shared CI module exposes those decisions in `cad_reference_ci.profiles` using the existing normalized product config. `ci_profile(config, requested, extended)` selects the configured ordinary or explicitly requested profile; when the product requires extended, reject any explicit profile override and select its configured extended profile. Validate the selected name. The owner still determines when extended is required and whether a narrative-only selection is permitted.

`secondary_runners(config, profile)` returns the existing additional runner labels in profile platform order; Linux is the primary runner. Cross-platform profiles must name a valid Linux-only secondary profile. `dispatch_profile(config, requested, target)` maps the existing runner labels to the observed operating system and rejects mismatch before work. Linux uses the selected profile; a secondary platform uses its declared secondary profile, including direct dispatch of a secondary profile referenced by a compatible parent. An absent target leaves the selected profile unchanged without consulting the host. The profile helper does not schedule work, choose caches, provision packages or infer a new event policy. The existing Rust action resolver traverses selected actions and their prerequisites in request/declaration order (depth-first), not the common declaration-priority topological order. Preserve this distinction: `dependencies.prerequisite_order(..., requested_order=True)` validates the same complete graph but retains the owner-requested order while inserting each prerequisite once before its dependent. `profiles.profile_actions(config, profile)` uses the existing `actions.<id>.needs` and `profiles.<id>.actions` declarations and this ordering; the product still owns action definitions and execution. The owner clears its secondary matrix for explicit local action/target execution as before.

## Action-scoped runner inputs

Forge Runtime and Forge Remote both derive ordinary runner requirements from the resolved action list and their existing `runner` and `toolchain` configuration. The shared read-only `runner.plan_rust_inputs(root, config, selected)` returns Rust enablement and toolchain version, the existing `input_key`, selected ordinary cache paths, Rust workspaces, Linux package names, evidence paths and ordinary artifact paths/name. Select each declared group whose actions intersect the already resolved actions; retain declared group/value order and deduplicate combined lists. Retain the existing default workspace `. -> target` and artifact name `build`. The caller owns action resolution and actual OS/package provisioning.

Preserve the existing cache fingerprint byte sequence exactly: for every declared `runner.cache_inputs` path in order, hash its UTF-8 repository-relative name, one NUL byte and its file bytes, using SHA-256. Require regular contained input files and reject missing files or symlink traversal. Validate action references and the consumed list/mapping shapes, including excluded groups. This legacy fingerprint is for ordinary cache compatibility, not a trusted attestation or locked dependency manifest. The optional common `runner.plan_shared_input_cache(root, config, selected, ordinary)` uses the existing owner declaration `runner.shared_input_cache`. When no matching action is selected, return an empty key/path pair without reading identity files. For an active group, require nonempty unique exact relative `.cache` paths without globs or overlap with the ordinary cache paths. Resolve the declared dotted identity fields to nonempty strings in the existing normalized configuration; optional identity files must be regular contained repository-relative files and contribute their SHA-256 values. Preserve the existing key: SHA-256 over UTF-8 `json.dumps(identity, sort_keys=True)` with the default separators, where identity contains `name`, `paths`, `identity` and, only when files are declared, `files`. This retains the Runtime file-based identity and Remote version-only identity without introducing a cache format. The owner chooses the identity declarations, cache lanes, artifact-name overrides, native/GUI setup and toolchain/lock verification. Do not fetch, install, restore, execute or publish during this decision.

## Auditability

Record configuration file paths and digests, normalized effective config (allowlisted), source revision, exact reference and dependency versions, discovered inventory and selection reasons. Do not retain duplicate copies of source configuration when the exact immutable source is directly retrievable. For integrated fixture planning, bind the root, all declared project configurations and all discovered module configurations and dependency declarations to the committed Git tree, including excluded owners. The configuration hash mapping and deterministic plan digest are verified by recomputing from trusted event inputs. Plan and actual results are separate; an expected job is not evidence that it ran.

## Python Job test selection

A requested test name selects an existing `test_<name>.py` file under the configured tests root. The CI resolver validates the exact filename and containment; no additional task registry is permitted. The external Scenario supplies selection and mock behavior independently. Historical registry-bearing plans remain readable, but new execution does not load tasks.yml.
