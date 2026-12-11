# CI implementation

The [CI design](../../../docs/dhf/architecture/ci.md) defines the entrypoint, execution and configuration rules.

| File | Responsibility |
| --- | --- |
| [ci.py](../src/cad_reference_ci/ci.py) | Top-level Python and CLI entrypoint |
| [roots.py](../src/cad_reference_ci/roots.py) | Load root mappings and project configuration; select affected roots and output paths |
| [items.py](../src/cad_reference_ci/items.py) | Discover and select shared modules |
| [module_checks.py](../src/cad_reference_ci/module_checks.py) | Run configured module tests |
| [project_checks.py](../src/cad_reference_ci/project_checks.py) | Plan and run project-local host tests |
| [jobs.py](../src/cad_reference_ci/jobs.py) | Resolve explicit Jobs, schedule selected tasks and write receipts |
| [runner.py](../src/cad_reference_ci/runner.py) | Install shared dependencies and invoke Python tests |

The shared-module path discovers all modules by default and installs their combined dependencies once. It attempts every selected module even after a test or process-start failure. The first failure is propagated after the tests finish. The explicit Job path writes separate task results and an aggregate conclusion. Both use the same test process call. Configuration and source validation errors are not treated as ordinary test failures.

The project host-check entrypoint resolves the plan, records its evidence and runs the selected projects on one runner. It retains the existing plan and per-project result formats. An ordinary process failure does not stop independent projects. CAD builds and publication are outside the current CI module.

[Unit Tests](../tests/) verify discovery, selection, the entrypoint, process failures and result recording.
