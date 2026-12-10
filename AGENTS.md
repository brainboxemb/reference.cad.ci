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
Use existing SCPF/catalog modules before proposing alternatives. Keep ci.yml declarative, build.yml focused, discovery in owner tooling and workflows orchestration-only. No new framework, workflow DSL, test framework or publication scheme. Document scope, impact and acceptance before nontrivial changes. Preserve independent workstreams, accepted evidence and source/publication branches. For this reference source repository, use the lightweight development model: issue branches target main directly, with successful exact-candidate CI and owner-authorized squash integration through the GitHub PR. Do not push source changes directly to main. The distributed consumer merge policy is separate and must retain integrated main/dev/exp behavior. Run the cheapest reliable tests first, then Integration Tests. Do not weaken tests or claim unexecuted tests. Report exact revision, evidence, timings, unresolved findings and blockers. Engineering text is English; chat follows the user language. Work through available gates in the current execution; never claim unattended work.

## Independent engineering work
Work independently through a coherent sequence of development, verification, integration preparation and documentation tasks. Aim for substantial uninterrupted active work periods (approximately 30 minutes when the execution environment permits), rather than returning after every small edit or test. Recheck completed test runs, fix failures, and proceed to the next authorized gate without routine approval requests. Keep unrelated work on the backlog; stop at a genuine blocker, a required owner decision, a safety boundary or the actual execution limit. Report observed results and unresolved work, not assumed elapsed time or background activity. Use normal, precise engineering English in code, comments, configuration, commit messages, issues, pull requests and engineering documentation; prefer established technical terms and avoid invented jargon, promotional language and unnecessary abstractions. Use the user's language in conversation.

## Repository development model
The owner selected lightweight MAIN-based development for both reference repositories on 2026-12-10. Main is the source baseline for new work. Retain existing dev/exp refs for controlled experiments and acceptance scenarios; do not require promotion through them. Until independent reference-local merge automation is qualified, use the normal GitHub PR merge gate with explicit owner authorization. Consumer policy trials must not mutate reference source branches. Test the reference against any explicitly selected branch, default main, resolving one exact SHA per run. Product consumers use qualified, published versioned snapshots.

## Engineering terminology
Use PR Checks, CI Build, Test Plan, Test Results, Test Report, Unit Tests, Integration Tests and Verification. Reserve Qualification for formal qualification processes. Use these terms in new and updated engineering documentation, CI workflows, software and reports. Keep historical records and existing machine-readable interfaces unchanged unless explicitly migrating them.

## CI performance baseline
Keep short related tasks on one runner with one environment setup. Do not allocate a runner to every task, scenario, planning or verification phase. Split only when a measured benefit or an actual platform/resource/isolation requirement justifies it. Establish the minimal wall-time baseline before optimizing larger builds. Keep execution and verification logic in owned software, not inline Python, shell programs or long orchestration sequences in workflow YAML. Workflows declare triggers, permissions, environment and concise tool entrypoints. Independent output publication and LOG collection remain asynchronous.

## Local infrastructure ownership
Keep reference-local software under `_local_root/modules/<owner>/src` and its tests under `_local_root/modules/<owner>/tests`. Do not distribute `_local_root` or use loose tools/checks/tests directories alongside the local modules. Consumer execution belongs to the installed reference copy in each fixture root, not the reference source checkout.

## Current design and documentation
State observable behavior in plain engineering English. Keep one current design per subject; module pages map the design to implementation rather than repeat it. Keep prior decisions and Test Results in change records or Git history, not appended to current design. Do not add historical LOG scanning, recovery or reporting without an explicit owner requirement. Current LOG acceptance concerns one completed attempt and its record.
