# Agent guidance — CAD CI Reference

## Start work
Check repository, branch, revision, owner-approved scope and live issues/PRs. Read README.md, docs/notes/plan.md and docs/dhf/README.md. Read only the applicable engineering authorities and skill instructions before editing.
Shared guidance: [BrainboxEmb agent entrypoint](https://github.com/brainboxemb/brainboxemb.meta/blob/main/AGENTS.md) and [CAD agent entrypoint](https://github.com/brainboxemb/meta.cad.solidcraft/blob/main/AGENTS.md). Local constraints must not silently contradict shared rules; record conflicts with the owner.

## Task routing
- CI/build: [CI architecture](docs/dhf/architecture/ci.md), [CI skill](.agents/skills/ci-change/SKILL.md).
- Integration/cleanup: [merge and cleanup](docs/dhf/architecture/merge-policy.md).
- Output/evidence: [output architecture](docs/dhf/architecture/outputs.md), [run evidence](docs/dhf/architecture/run-evidence.md), [configuration](docs/dhf/architecture/configuration.md).
- Pages/Hugo: [publication](docs/dhf/architecture/publication.md), [style](docs/dhf/architecture/website.md).
- Audits: [audit criteria](docs/dhf/verification/audit.md), [audit skill](.agents/skills/repository-audit/SKILL.md).
- Documentation: [repository structure](docs/dhf/architecture/repository-structure.md).

## Local constraints
Use existing SCPF/catalog modules before proposing alternatives. Keep ci.yml declarative, build.yml focused, discovery in owner tooling and workflows orchestration-only. No new framework, workflow DSL, test framework or publication scheme. Document scope, impact and acceptance before nontrivial changes. Preserve independent workstreams, accepted evidence and source/publication branches. Use issue branches and owner-authorized merge policy; no direct merge fallback after bootstrap. Qualify changes at the cheapest reliable layer, then at the outer gate. Do not weaken tests or claim unexecuted tests. Report exact revision, evidence, timings, unresolved findings and blockers. Engineering text is English; chat follows the user language. Work through available gates in the current execution; never claim unattended work.

## Independent engineering work
Work independently through a coherent sequence of development, verification, integration preparation and documentation tasks. Aim for substantial uninterrupted active work periods (approximately 30 minutes when the execution environment permits), rather than returning after every small edit or test. Recheck completed qualification runs, fix failures, and proceed to the next authorized gate without routine approval requests. Keep unrelated work on the backlog; stop at a genuine blocker, a required owner decision, a safety boundary or the actual execution limit. Report observed results and unresolved work, not assumed elapsed time or background activity. Use normal, precise engineering English in code, comments, configuration, commit messages, issues, pull requests and engineering documentation; prefer established technical terms and avoid invented jargon, promotional language and unnecessary abstractions. Use the user's language in conversation.
