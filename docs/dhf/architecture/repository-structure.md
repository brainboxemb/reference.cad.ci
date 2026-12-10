# Repository structure and audience

Candidate standard. Reuse [portfolio documentation guidance](https://github.com/brainboxemb/brainboxemb.meta/blob/main/docs/20-13-repository-documentation.md) and [CAD development models](https://github.com/brainboxemb/meta.cad.solidcraft/blob/main/docs/repository-development-models.md).

| Location | Responsibility |
|---|---|
| README.md | Human overview, usage, navigation |
| AGENTS.md | Short agent entrypoint, scope, task routing and local exceptions |
| .agents/skills/<name>/SKILL.md | Task-specific instructions, references and verification |
| docs/dhf/ | Controlled architecture, specifications, verification, changes, risks, history |
| docs/notes/ | Current plan, handoff, research, proposals, archive |
| modules/ | Executable owners: ci, build, verification, documentation, pages, run-evidence, merge-policy, branch-cleanup, release |
| site/ | Hugo source, layouts and assets |
| .github/workflows/ | Reference-local orchestration only; excluded from distribution |
| _local_root/ | Reference-local configuration and modules (`modules/ci`, `modules/pages`, each with `src` and `tests`); excluded from distribution |
| workflows/ | Consumer workflow sources mapped to .github/workflows/ in snapshots |
| ci.yml | Durable declarative CI policy |
| build.yml | Focused work selection, not expanded inventories |

Keep human and agent access separate without duplicating technical truth. Generate revision-bound machine-readable context only where it reduces measured retrieval costs. Validate freshness and offer direct source fallback. Skills use name and description front matter and explicit links from AGENTS; native discovery by each agent is a separate acceptance question. Keep directory README indexes where they own a documentation collection. Do not create empty ceremonial folders.

Reference demonstrates integrated behavior; preserve the light profile in tool templates when no integration lane is needed. The three target products require integrated capabilities. Meta owns portfolio/CAD principles; reference owns implementation evidence; templates own acceptance before production adoption. Do not silently override meta.
