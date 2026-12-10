# System architecture

**Implementation status:** the initial MAIN implementation passed its CI Build and independent snapshot Integration Tests. The architecture also describes features that are not implemented or have not passed live GitHub tests; consult the [current plan](../../notes/plan.md) for the distinction.

```mermaid
flowchart TD
    A[Reference source] --> B[PR Checks]
    B --> C[Reference MAIN]
    C --> D[CI Build]
    C --> E[Independent test repository]
    E --> F[Integration Tests against selected branch]
    F --> G[Versioned snapshot release - planned]
    G --> H[Product consumers - planned]
    D --> I[BUILD / DOC / PAGES / LOG - planned publication]
```

| Subject | Document |
|---|---|
| Repository layout | [Repository structure](repository-structure.md) |
| CI flow | [CI system architecture](ci.md) |
| Job plans | [Jobs and task execution](jobs.md) |
| Configuration and decisions | [Configuration](configuration.md) |
| Output responsibilities | [Output architecture](outputs.md) |
| Run evidence and logging | [Run evidence](run-evidence.md) |
| Merge and cleanup | [Merge policy](merge-policy.md) |
| Publication | [Independent publication](publication.md) |
| Hugo website | [Website](website.md) |
| Multi-root projects | [Multi-root planning](multi-root.md) |
| Versioned snapshots | [Distribution](distribution.md) |

See [output requirements](../specifications/output-infrastructure.md) and [verification specification](../verification/output-infrastructure.md) for precise expected behavior and tests.

[Documentation guide](../../README.md) · [Current plan](../../notes/plan.md)
