# Output architecture

Status: candidate design for issue #9; no executable acceptance. The owner requires independent BUILD, DOC, PAGES and retained execution logs before further product integration. This document owns output boundaries and shared identities; [publication](publication.md) owns the write lifecycle and [run evidence](run-evidence.md) owns LOG.

## Responsibilities

| Output | Owner | Inputs | Contents | Does not do |
|---|---|---|---|---|
| BUILD | Build, with Verification | Exact source, resolved plan, runtime | Compiled artifacts, CAD results, tests, evidence, qualification manifest | Publish failed candidate as accepted output |
| DOC | Documentation | Controlled source, explicitly selected BUILD evidence | Human content, structured data, agent index, projection manifest | Run CAD, compile products, render website |
| PAGES | Pages | Exact DOC projection, selected BUILD assets, trusted site source | Hugo HTML/assets, route and publication manifest | Recompute BUILD or canonical documentation |
| LOG | Run evidence | Workflow metadata and execution records from all owners | Decisions, configuration, timings, outcomes, diagnostics and raw logs | Decide qualification or replace accepted product output |

Source docs/ remains authored documentation; generated DOC is not an alternate authority. Human and agent views derive from the same controlled sources. A current DOC projection may contain older verification evidence, clearly identified as stale. PAGES cannot silently label that evidence current.

```mermaid
flowchart LR
    S[Exact source revision] --> B[Build and verification]
    S --> D[Documentation]
    B -->|Accepted evidence identity| D
    D -->|Exact projection| P[Hugo Pages]
    B -->|Referenced assets| P
    B -. execution records .-> L[LOG]
    D -. execution records .-> L
    P -. execution records .-> L
    C[CI planning and integration] -. execution records .-> L
```

Arrows express data dependencies, not mandatory workflow chaining. A documentation-only refresh may use the last accepted BUILD. A style-only Pages refresh can use an unchanged DOC. LOG captures failures as well as successes independently.

## Namespaces and physical storage

Three independent axes: output kind, scope (main/test/dev/exp), and project ID. Run identity is an additional axis for historical evidence, not a source branch or project. LOG directory names start with UTC timestamp, then elapsed seconds and recognizable run context; see [run naming](run-evidence.md#run-identity-and-files). TEST denotes candidate review output, not the independent acceptance repository.

Proposed physical layout follows existing CBPF scope refs rather than a new monolithic generated branch. The existing catalog's single build branch with scope directories is a migration input, not a second preferred layout.

| Output | Local candidate location | Durable location |
|---|---|---|
| BUILD | build/<scope>/<project>/ | refs/heads/build/<scope>, project directories |
| DOC | doc/<scope>/<project>/ | refs/heads/doc/<scope>, project directories |
| PAGES | pages/<scope>/ | refs/heads/gh-pages, scoped routes |
| LOG | log/<run-name>/ | refs/heads/log, runs/<run-name>/ (structured records); raw archive storage see run evidence |

Single-root consumers omit the project path segment for compatibility. The PAGES MAIN route is / and other scope routes are /test/, /dev/, /exp/. Multi-root projects appear below their scope, e.g. /lib/ and /dev/cad/. Shared navigation and assets remain owned by the Pages module. Reserved scope names cannot be project routes. A scope-level manifest indexes project manifests; partial updates retain the original identity of unchanged projects.

The Git branch name build cannot coexist with build/main; similarly for doc and log. Audit and migrate existing generated refs explicitly; no automatic deletion or renaming. Protect all generated refs from source-branch cleanup. These physical names are proposed for acceptance, not yet deployed.

## Manifest interfaces

Each output has a small versioned manifest, with a scope index for multi-root consumers. Minimum common fields: schema, kind, repository, scope, project (null for scope index or single-root), source_ref, source_sha, producing workflow/run/attempt, reference_version, inputs and file inventory (relative path, size, SHA-256). Input identities reference immutable commits or artifacts, not just moving branch names. Exclude the manifest itself from its own file hashes. An index includes the manifest digests of included projects.

Additional fields by kind:

| Kind | Required identity |
|---|---|
| BUILD | Resolved plan digest, effective configuration digest, tested tree, qualification status, selected checks, runtime identity and any adoption receipt |
| DOC | Controlled source SHA, selected BUILD ref and commit, BUILD source SHA, documentation generator SHA, per-project stale/absent/current state |
| PAGES | Exact DOC commit, referenced BUILD commits, renderer SHA, Hugo/theme versions, base URL and route/asset verification |
| LOG | Exact run and attempt identity, record availability and integrity; no claim of product acceptance |

An output's own final Git commit cannot be embedded in the tree it hashes. The publication receipt records the resulting commit externally. DOC and PAGES record their upstream commit identities after resolution, before work begins.

## Reuse sources

- [CBPF build evidence publisher](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/bc3064d91210dbbad967da9184786a335ed24f28/modules/build/src/forge_dev_tools/publish_evidence.py): exact source and target refs, historical preservation, separate evidence publication.
- [CBPF documentation projection](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/bc3064d91210dbbad967da9184786a335ed24f28/modules/pages/src/forge_dev_tools/pages/doc_projection.py): pinned inputs, staging, controlled source and stale agent evidence. Extract/reuse with Documentation ownership rather than duplicating.
- [CBPF Pages architecture](https://github.com/brainboxemb/lib.py.cad.cbpf/blob/bc3064d91210dbbad967da9184786a335ed24f28/docs/dhf/architecture/documentation.md): Hugo/Hextra, data and presentation boundaries.

Before implementation reconcile these sources with the existing reference distribution and multi-root candidates. Do not copy model-specific logic into generic output owners.

Owner decision (2026-12-10): one permanent generated LOG branch per repository, with all scopes and attempts together; no separate log repository or service. The test repository ref has been initialized with an empty index. Automatic publication and complete raw retention are not yet qualified. LOG must be protected by the eventual merge/cleanup policy.
