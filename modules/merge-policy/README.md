# Merge policy

Executable Python module imported from the pinned SCPF baseline. Candidate only; the write-capable workflow is disabled by default.

- [Architecture](docs/architecture.md)
- [System merge requirements](../../docs/dhf/architecture/merge-policy.md)
- [Source](src/cad_model_merge_policy/)
- [Tests](tests/)

Run from repository root with PYTHONPATH set to modules/merge-policy/src:
`python -m unittest discover -s modules/merge-policy/tests -v`.
