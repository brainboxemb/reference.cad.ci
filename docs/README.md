# Engineering documentation

This is the human reading entrypoint. Start with the architecture; use the detailed specifications and test records when investigating a particular behavior.

## Reading order

1. [Repository structure](dhf/architecture/repository-structure.md) — where source, local tooling, consumer workflows and documentation live.
2. [CI system architecture](dhf/architecture/ci.md) — triggers, planning, execution and reporting.
3. [Output architecture](dhf/architecture/outputs.md) — BUILD, DOC, PAGES and LOG responsibilities.
4. [Configuration](dhf/architecture/configuration.md) and [multi-root planning](dhf/architecture/multi-root.md) — configuration ownership and project selection.
5. [Run evidence](dhf/architecture/run-evidence.md) — timing, decisions, test results and logs.
6. [Merge policy](dhf/architecture/merge-policy.md) and [publication](dhf/architecture/publication.md) — source integration and output publication.
7. [Distribution](dhf/architecture/distribution.md) — independent branch tests and versioned snapshots.

## Document types

| Collection | Purpose |
|---|---|
| [Architecture](dhf/architecture/README.md) | System and module design |
| [Specifications](dhf/specifications/README.md) | Required behavior |
| [Verification](dhf/verification/README.md) | Test methods and observed results |
| [Current plan](notes/plan.md) | Implemented, tested and remaining work |
| [Change history](dhf/changes/README.md) | Historical decisions and changes |
| [DHF index](dhf/README.md) | Complete engineering document collection |

The GitHub Markdown links are the current reading interface. The Hugo fixture demonstrates the intended website style but does not yet publish these documents as a complete website. The future site must render the same maintained Markdown sources rather than introduce duplicate technical documentation.

[Repository home](../README.md) · [Agent entrypoint](../AGENTS.md)
