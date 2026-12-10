# Configuration and execution decisions

Status: candidate. Root ci.yml owns durable repository policy. Local build.yml owns explicit work selection; a project-local ci.yml owns product configuration, never repository branch/publication policy. Module ci.yml owns discovery metadata. Existing single-root configurations remain valid. See [output architecture](outputs.md) and [run evidence](run-evidence.md).

## Configuration layers

| Layer | Authority |
|---|---|
| Repository ci.yml | Source branches, generated output policy, project roots, required qualification, pinned dependencies, logging policy |
| Project ci.yml | Product profile, paths and product-specific dependencies/runtime within permitted repository policy |
| Module/model ci.yml | Item ID, ownership, watch paths and supported tasks |
| build.yml | Explicit focused selection for permitted temporary feedback; no expanded inventory or policy override |
| GitHub event / authorized input | Exact source, trigger, branch roles, requested mode and authorized scope |
| Resolved plan | Derived immutable record, not another editable configuration |

Resolve one exact source revision; validate schema and paths; determine branch/event eligibility; discover owners; apply authorized selection and dependency expansion; bind required checks and output intent. Record requested and effective values, their source and reason for every override or rejection. Unknown or invalid settings fail closed. Missing selection history falls back to full where required; missing runtime identity cannot be guessed.

```mermaid
flowchart TD
    A[Exact source and event] --> B[Validate repository policy]
    B --> C[Discover project and item owners]
    C --> D{Authorized mode}
    D -->|Focused draft| F[Apply valid requested selection]
    D -->|Ready or required full| G[Complete required checks]
    D -->|Docs only| H[Documentation checks only]
    F --> I[Resolve prerequisites and outputs]
    G --> I
    H --> I
    I --> J[Record effective config and plan]
    J --> K[Schedule independent work]
```

Draft work may be focused; Ready/permanent acceptance cannot be weakened by build.yml. Docs-only classification is based on actual affected paths and existing approved policy; unknown executable impact must not be classified as docs only. Actual selection reasons are written by CI, not reconstructed by a report.

## Candidate compact configuration

Illustration only; not an implemented schema or a replacement for existing product settings.

```yaml
schema: 1
branches:
  stable: main
  development: dev
  experimental: exp
generated:
  build_prefix: build
  doc_prefix: doc
  pages_branch: gh-pages
  log_branch: log
roots:
  modules: modules
  output: build
  projects:
    lib: lib
    cad: cad
    tool: tool
logging:
  raw_retention_days: 90
```

The existing roots.output is the local BUILD root; DOC, PAGES and LOG have distinct default staging roots. Whether non-default paths need configuration is an acceptance question, not a reason to expand ci.yml. Scope names derive from policy, not from four manually enumerated workflow matrices. Retention values are limited by GitHub settings and security requirements. Existing generated.build_branch consumers need an explicit migration or compatibility adapter; do not accept ambiguous simultaneous settings.

## Auditability

Record configuration file paths and digests, normalized effective config (allowlisted), source revision, exact reference and dependency versions, discovered inventory and selection reasons. Do not retain duplicate copies of source configuration when the exact immutable source is directly retrievable. Plan and actual results are separate; an expected job is not evidence that it ran.

## Python Job test selection

A requested test name selects an existing `test_<name>.py` file under the configured tests root. The CI resolver validates the exact filename and containment; no additional task registry is permitted. The external Scenario supplies selection and mock behavior independently. Historical registry-bearing plans remain readable, but new execution does not load tasks.yml.
