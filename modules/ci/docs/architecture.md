# CI implementation

The [CI design](../../../docs/dhf/architecture/ci.md) defines the entrypoint, execution and configuration rules.

| File | Responsibility |
| --- | --- |
| [ci.py](../src/cad_reference_ci/ci.py) | Top-level Python and CLI entrypoint; compose and verify integrated plans; call isolated execution |
| [roots.py](../src/cad_reference_ci/roots.py) | Load root mappings and project configuration; select affected roots and output paths |
| [changes.py](../src/cad_reference_ci/changes.py) | Validate event and checkout identity; read complete changed paths |
| [policy_checks.py](../src/cad_reference_ci/policy_checks.py) | Compare exact target and candidate durable policy inventories for review and the unchanged-policy gate |
| [dependencies.py](../src/cad_reference_ci/dependencies.py) | Validate owner-provided dependency graphs and derive deterministic upstream/downstream order |
| [items.py](../src/cad_reference_ci/items.py) | Discover shared modules and select affected owners using watch and impact |
| [module_checks.py](../src/cad_reference_ci/module_checks.py) | Plan affected module checks or run configured module tests |
| [project_checks.py](../src/cad_reference_ci/project_checks.py) | Plan required/requested host scope and run explicit project-local host tests |
| [consumer_checks.py](../src/cad_reference_ci/consumer_checks.py) | Execute verified consumer selections and retain separate owner receipts |
| [jobs.py](../src/cad_reference_ci/jobs.py) | Resolve explicit Jobs, schedule selected tasks and write receipts |
| [runner.py](../src/cad_reference_ci/runner.py) | Install shared dependencies and invoke Python tests |

The shared-module path discovers all modules by default and installs their combined dependencies once. It attempts every selected module even after a test or process-start failure. The first failure is propagated after the tests finish. The explicit Job path writes separate task results and an aggregate conclusion. Both use the same test process call. Configuration and source validation errors are not treated as ordinary test failures.

The project host-check entrypoint resolves the plan, records its evidence and runs the selected projects on one runner. It retains the existing plan and per-project result formats. An ordinary process failure does not stop independent projects. The isolated consumer executor uses exact selected owners from a verified PR plan, shares module dependency setup and records per-owner outcomes without reselecting from build.yml. CAD builds and publication are outside the current CI module.

[Unit Tests](../tests/) verify discovery, selection, the entrypoint, process failures and result recording.
