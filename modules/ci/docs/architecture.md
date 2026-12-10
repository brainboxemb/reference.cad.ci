# CI module architecture

Candidate multi-root planning based on the existing schema-1 CAD library/catalog root configuration convention. See [system architecture](../../../docs/dhf/architecture/ci.md) and [multi-root design](../../../docs/dhf/architecture/multi-root.md).

| File | Responsibility |
|---|---|
| [roots.py](../src/cad_reference_ci/roots.py) | Load root mappings, validate project-local configuration, select affected roots and derive output paths |
| [__main__.py](../src/cad_reference_ci/__main__.py) | JSON inspection of root plan |
| [test_roots.py](../tests/test_roots.py) | Positive and negative root planning cases |

No product execution, Git diff collection, branch validation or publication in this candidate. The workflow/build owners must feed changed paths, including both sides of renames, and use the selected project roots. Unknown/shared paths conservatively select every project. Full qualification selects all roots explicitly. The existing single-root form remains valid, with unchanged output path.

## Shared module qualification

[items.py](../src/cad_reference_ci/items.py) and the module portion of [runner.py](../src/cad_reference_ci/runner.py) are adapted from the pinned SCPF implementation. [module_checks.py](../src/cad_reference_ci/module_checks.py) exposes module discovery and execution to GitHub. Module-local ci.yml files are the inventory; the workflow obtains its matrix from discovery, then runs the existing unittest mechanism in independent jobs with fail-fast disabled. [Module checks](../tests/test_module_checks.py) verify the mapping and runner. This gate intentionally runs all discovered modules until change-selection policy is integrated; no product-root build is claimed.

## Project-local host checks

[project_checks.py](../src/cad_reference_ci/project_checks.py) discovers host unit checks from project-local configuration and calls the same unittest invocation as [runner.py](../src/cad_reference_ci/runner.py). The `plan` command emits the selected host-check matrix and lists roots without a host-test configuration. `run` executes one project using its own source and working directory and writes `build/<scope>/<project>/host-tests.json` even on subprocess failure. [Project checks tests](../tests/test_project_checks.py) exercise actual subprocesses and independent pass/fail evidence. This entrypoint does not execute build tasks, CAD geometry, product dependency installation or publication; no full product qualification is implied. The workflow can schedule separate project jobs without an internal scheduling framework.

Exact-source guard: a project with uncommitted changes cannot produce host qualification evidence for the checked-out SHA. The runner prevents Python bytecode writes and rechecks the product root and HEAD before reporting success. This is a local candidate check, not a durable publication gate.

## Planning evidence

The host-check planner optionally writes a structured producer record using `plan --evidence <new-file>`. Root selection and reason codes come from the same `RepositoryRoots.selection` call that selects work; `resolve_plan` builds the actual matrix and records host-check inclusion/exclusion, consumed configuration values, plan digest and monotonic elapsed time. The CLI records its checkout SHA as a producer identity. This is a host-check plan, not complete repository qualification, and does not infer a CAD result or dump the complete configuration. The independent collector owns later run-attempt binding and trust validation.

## Resolved Jobs

[jobs.py](../src/cad_reference_ci/jobs.py) resolves an explicit owner task selection to an immutable Test Plan, using the existing root model and runner. It emits a GitHub matrix and validates the exact plan again before a worker executes a selected test file. See [Job architecture](../../../docs/dhf/architecture/jobs.md). No internal scheduler or arbitrary command language.
