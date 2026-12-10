# CAD CI Reference

Reusable CI infrastructure for CAD libraries, model catalogs and tools.

**Status:** MAIN contains the initial working reference implementation. The [MAIN CI Build](https://github.com/brainboxemb/reference.cad.ci/actions/runs/48585746922) and [independent Integration Tests](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48585830364) passed for the initial MAIN baseline. Live GitHub lifecycle operations and product adoption are not yet complete.

## Start here

| Read | Purpose |
|---|---|
| [Documentation guide](docs/README.md) | Reading order and navigation |
| [System architecture](docs/dhf/architecture/README.md) | Responsibilities and data flow |
| [CI](docs/dhf/architecture/ci.md) | How workflows plan and run tests |
| [Output infrastructure](docs/dhf/architecture/outputs.md) | BUILD, DOC, PAGES and LOG |
| [Distribution](docs/dhf/architecture/distribution.md) | Branch-based tests and published snapshots |
| [Current status and plan](docs/notes/plan.md) | Implemented features, open work and next steps |
| [Test repository](https://github.com/brainboxemb/reference.cad.ci.test) | Independent Integration Tests |

Read the system architecture before module implementation details. The Markdown documentation is available directly on GitHub. Hugo is currently tested as a local build fixture; a published documentation website is not yet available.

## Source modules

| Component | Source |
|---|---|
| CI and multi-root planning | [modules/ci](modules/ci/README.md) |
| Merge policy | [modules/merge-policy](modules/merge-policy/README.md) |
| Branch cleanup | [modules/branch-cleanup](modules/branch-cleanup/README.md) |
| Versioned snapshots | [modules/release](modules/release/README.md) |
| Run evidence | [modules/run-evidence](modules/run-evidence/README.md) |
| Hugo reference site | [site](site/README.md) |

The reference itself uses [independent local tooling](_local_root/README.md) and issue-to-main PRs. [Consumer workflows](workflows/) are distributed separately. [AGENTS.md](AGENTS.md) is the engineering agent entrypoint.

Target repositories: CAD catalog, CBPF library and remote tool. Adopt through tested, published versioned snapshots; no production adoption has occurred.
