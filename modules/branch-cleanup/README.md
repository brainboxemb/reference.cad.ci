# Branch cleanup

Executable Python module imported from the pinned SCPF baseline. Candidate only; no automatic deletion workflow is enabled.

- [Architecture](docs/architecture.md)
- [System merge and cleanup requirements](../../docs/dhf/architecture/merge-policy.md)
- [Source](src/cad_model_branch_cleanup/)
- [Tests](tests/)

Run from repository root with PYTHONPATH set to modules/branch-cleanup/src and PyYAML installed:
`python -m unittest discover -s modules/branch-cleanup/tests -v`.
