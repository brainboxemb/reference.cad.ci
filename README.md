# CAD CI Reference

Status: integrated executable candidate; live publication and production adoption are not accepted.

One reusable reference for CAD CI, build evidence, merge and cleanup policy, versioned snapshots, run evidence, GitHub Pages and Hugo presentation. Existing SCPF/catalog implementations and shared meta conventions are the starting point.

| Component | Source |
|---|---|
| CI and multi-root planning | [modules/ci](modules/ci/README.md) |
| Merge policy | [modules/merge-policy](modules/merge-policy/README.md) |
| Branch cleanup | [modules/branch-cleanup](modules/branch-cleanup/README.md) |
| Versioned snapshots | [modules/release](modules/release/README.md) |
| Run evidence | [modules/run-evidence](modules/run-evidence/README.md) |
| Hugo reference site | [site](site/README.md) |

- [Reference-local development infrastructure](_local_root/README.md)
- [Consumer workflow sources](workflows/)
- [Architecture](docs/dhf/architecture/README.md)
- [Agent entrypoint](AGENTS.md)
- [Current plan](docs/notes/plan.md)
- [Independent qualification consumer](https://github.com/brainboxemb/reference.cad.ci.test)

Target repositories: `2026-011-04.cad.cbpf.catalog`, `lib.py.cad.cbpf`, `tool.rs.cbpf.remote`. No production adoption until qualification.
