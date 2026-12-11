# Agent guidance — CI reference

This repository owns the shared CI architecture, policy and implementation. The independent `reference.cad.ci.test` repository verifies the installed reference's behavior.

## Read before editing

Read [README](README.md), [current plan](docs/notes/plan.md) and the applicable documents below. Follow the [shared agent guidance](https://github.com/brainboxemb/brainboxemb.meta/blob/main/AGENTS.md) and [CAD guidance](https://github.com/brainboxemb/meta.cad.solidcraft/blob/main/AGENTS.md); raise conflicts with the owner.

| Work | Authority |
| --- | --- |
| CI and configuration | [CI architecture](docs/dhf/architecture/ci.md), [Jobs](docs/dhf/architecture/jobs.md), [configuration](docs/dhf/architecture/configuration.md), [CI skill](.agents/skills/ci-change/SKILL.md) |
| Merge and cleanup | [Merge policy](docs/dhf/architecture/merge-policy.md) |
| Outputs and LOG | [Outputs](docs/dhf/architecture/outputs.md), [LOG](docs/dhf/architecture/run-evidence.md), [publication](docs/dhf/architecture/publication.md) |
| Distribution | [Distribution](docs/dhf/architecture/distribution.md) |
| Pages | [Website](docs/dhf/architecture/website.md) |
| Audit | [Audit criteria](docs/dhf/verification/audit.md), [audit skill](.agents/skills/repository-audit/SKILL.md) |
| Documentation | [Documentation index](docs/README.md), [repository structure](docs/dhf/architecture/repository-structure.md) |

## Development rules

- Define the required behavior in the relevant architecture document and the inputs, expected results and verification method in the Test Plan before changing the implementation.
- Use the top-level Python CI entrypoint and separate modules with clear Python interfaces. Standardize common CI behavior across consumer repositories; keep product-specific execution in the owning modules.
- Use existing Python and unittest.mock facilities. Do not add a workflow language, mock framework, task registry or unnecessary configuration. Mock external dependencies, not the CI behavior being verified.
- Keep GitHub Actions responsible for triggers, permissions, environment and concise entrypoint calls. No inline Python or shell programs. Keep LOG and output publication independent.
- Implement only required behavior. Keep short related tests on one runner with one environment setup. Add runners only for a demonstrated performance, platform or isolation requirement.

## Working practice

- Check repository, branch, revision, approved scope and active issues/PRs before editing.
- Work on issue branches targeting MAIN; squash-integrate in-scope changes autonomously after successful exact-candidate PR Checks and applicable independent acceptance. The owner has granted standing authorization for this reference/test repository workflow (2026-12-11); no separate merge request is required. Verify permanent MAIN after integration. Do not use DEV or push source directly to MAIN. EXP remains optional for isolated sanity tests. Production consumer policy and privileged changes require their own authorization.
- Run the cheapest reliable tests first, then independent Integration Tests. Use live workflows only to verify behavior that requires them. Preserve accepted evidence and existing data formats unless a migration is approved.
- Continue through related authorized work and verification without stopping after every small change. Aim for approximately 30 minutes of active work when the environment permits. Stop at a genuine blocker, required decision or execution limit; report actual results, revisions, timings and remaining work. Never claim unattended work.
- Use plain engineering English in repository content. Use PR Checks, CI Build, Test Plan, Test Results, Test Report, Unit Tests, Integration Tests and Verification; reserve Qualification for formal qualification.

## Documentation

Keep this file as standing instructions, not a development log. Maintain one current design per subject and one current Test Plan for each test scope. Put decisions, past results and implementation history in issues, change records or Test Reports. Do not duplicate design text in agent files or module guides.

## Repository rules

- Reuse existing SCPF/catalog modules where applicable. Keep `ci.yml` declarative and `build.yml` focused. Keep discovery and execution in the responsible Python modules.
- Keep the consumer entrypoint in `modules/ci/src/cad_reference_ci/ci.py`. Do not put Scenario-specific code or expected results in the reference implementation.
- Keep reference-local tooling in `_local_root/modules/<owner>/src` and its tests in `_local_root/modules/<owner>/tests`. Do not distribute `_local_root`.
- Test any explicitly selected reference branch (default main). Resolve one exact SHA per run. Product consumers use tested, published versioned snapshots.
- Keep source development and consumer lifecycle trials separate. Do not activate unverified write paths or modify production repositories without approval.
- LOG records the current completed attempt. Do not add historical scanning, recovery or reporting without an explicit requirement.
