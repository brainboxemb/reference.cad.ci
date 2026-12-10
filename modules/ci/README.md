# CI module

Run the configured shared-module Unit Tests with `python -m cad_reference_ci.ci --modules` and `PYTHONPATH=modules/ci/src`. The same Python entrypoint runs explicit test Jobs through `run_job`.

See the [CI design](../../docs/dhf/architecture/ci.md) and [implementation](docs/architecture.md). CAD engine builds are not implemented here.
