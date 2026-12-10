# Branch cleanup module architecture

Status: describes the imported candidate and its known limitations. System policy is owned by [merge and cleanup](../../../docs/dhf/architecture/merge-policy.md).

## Boundaries and interfaces

Inputs: repository, post-merge event fields or sweep command, root ci.yml, GH_TOKEN. Entrypoint: python -m cad_model_branch_cleanup. Output: deleted/kept or list of deleted branches. GitHub adapter performs branch and PR queries and ref deletion.

| Source | Responsibility |
|---|---|
| [config.py](../src/cad_model_branch_cleanup/config.py) | Parse branch policy from root ci.yml |
| [policy.py](../src/cad_model_branch_cleanup/policy.py) | Pure temporary-branch and eligibility rules |
| [service.py](../src/cad_model_branch_cleanup/service.py) | Post-merge and sweep orchestration |
| [github.py](../src/cad_model_branch_cleanup/github.py) | GitHub query and delete operations |
| [__main__.py](../src/cad_model_branch_cleanup/__main__.py) | CLI and dependency wiring |

```mermaid
flowchart TD
    A[Post-merge or sweep] --> B[Load branch policy]
    B --> C{Temporary and eligible?}
    C -->|No| D[Keep]
    C -->|Yes| E[GitHub deletion adapter]
    E --> F[Report deletion]
```

This diagram reflects the existing implementation, not the desired safe deletion guarantee. Post-merge currently trusts event fields, and sweep checks open and merged PRs by branch name. Neither binds deletion to the exact qualified head; the adapter queries only the first page and treats some deletion failures as no-ops. A reused or advanced branch must not be deleted. These gaps require correction and independent negative tests before enabling writes.

## Verification

[Pure policy tests](../tests/test_policy.py) and [service tests](../tests/test_service.py) cover branch classification and basic deletion eligibility. Add exact-head, race, pagination and GitHub error behavior tests; live deletion acceptance belongs to the independent test repository.
