# Reference release module

Candidate local implementation of versioned distribution. No GitHub publication or consumer update is enabled.

[Architecture](docs/architecture.md) · [Tests](tests/) · [System distribution](../../docs/dhf/architecture/distribution.md).

From the repository root, set PYTHONPATH to modules/release/src. Assemble with python -m cad_reference_release assemble --source-sha EXACT_SHA --selection selection.json --version 1.0.0 --output reference-1.0.0.zip. Selection is a JSON array of exact tracked files. Verify with python -m cad_reference_release verify --archive reference-1.0.0.zip --version 1.0.0 --source-sha EXACT_SHA. These commands do not publish or install a release.
