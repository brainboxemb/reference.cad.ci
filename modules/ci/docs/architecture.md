# CI module architecture

Candidate multi-root planning based on the existing schema-1 CAD library/catalog root configuration convention. See [system architecture](../../../docs/dhf/architecture/ci.md) and [multi-root design](../../../docs/dhf/architecture/multi-root.md).

| File | Responsibility |
|---|---|
| [roots.py](../src/cad_reference_ci/roots.py) | Load root mappings, validate project-local configuration, select affected roots and derive output paths |
| [__main__.py](../src/cad_reference_ci/__main__.py) | JSON inspection of root plan |
| [test_roots.py](../tests/test_roots.py) | Positive and negative root planning cases |

No product execution, Git diff collection, branch validation or publication in this candidate. The workflow/build owners must feed changed paths, including both sides of renames, and use the selected project roots. Unknown/shared paths conservatively select every project. Full qualification selects all roots explicitly. The existing single-root form remains valid, with unchanged output path.
