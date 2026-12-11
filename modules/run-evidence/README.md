# Run evidence

Collect and record one completed GitHub Actions run attempt. See the [LOG design](../../docs/dhf/architecture/run-evidence.md) for the record format, publication rules and limits.

The [module implementation](docs/architecture.md) lists the entrypoints. [Unit Tests](tests/) use controlled responses and temporary Git repositories. The independent test repository checks its current Scenario results and the completed-run archive; historical scans are not required.
