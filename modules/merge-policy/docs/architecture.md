# Merge policy module architecture

Status: describes the imported candidate, not qualified live behavior. System policy is owned by [merge and cleanup](../../../docs/dhf/architecture/merge-policy.md).

## Boundaries and interfaces

Input: owner command, repository, PR number, actor, repository owner, resolution prefix, GH_TOKEN. Entrypoint: python -m cad_model_merge_policy. Output: merge commit SHA or already-merged result; failure raises an error. Side effects: GitHub merge/ref API, permanent CI and cleanup dispatch, resolution PR/ref cleanup.

| Source | Responsibility |
|---|---|
| [policy.py](../src/cad_model_merge_policy/policy.py) | Pure allowed branch pairs and merge method |
| [resolution.py](../src/cad_model_merge_policy/resolution.py) | Parse reviewed resolution command and verify merge object |
| [__main__.py](../src/cad_model_merge_policy/__main__.py) | CLI, actor validation, GitHub adapter and normal/resolved execution |

```mermaid
flowchart TD
    A[Owner command] --> B{Authorized actor?}
    B -->|No| F[Reject]
    B -->|Yes| C{Command}
    C -->|Normal| D[Read PR and classify branch pair]
    D --> E[Require non-draft exact green CI]
    E --> G[Merge with expected head SHA]
    C -->|Resolved| H[Validate original PR and review tree]
    H --> I[Recheck source refs and evidence]
    I --> J[Create and verify merge object]
    J --> K[Advance target ref]
    G --> L[Dispatch CI and cleanup]
    K --> L
```

## Verification and gaps

[Policy tests](../tests/test_policy.py) exercise classification, CI selection, governance paths and resolution orchestration using mocks. [Resolution tests](../tests/test_resolution.py) exercise parsing and merge object identity. These are unit-level checks; live acceptance is separate. The imported governance paths still refer to the SCPF layout; normal merge must be reviewed for same-repository head and exact base/qualification semantics. Cleanup dispatch currently targets a workflow not yet enabled here. Do not activate writes until these gaps are addressed and live acceptance passes.
