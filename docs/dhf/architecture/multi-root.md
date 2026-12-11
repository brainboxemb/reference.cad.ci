# Multiple product roots

Owner requirement: one test repository must contain several project types, not separate copies of CI. Support a library, CAD catalog and tool in the same repository with one shared CI lifecycle. Preserve the existing single-project repository convention.

```text
ci.yml
modules/
.github/workflows/
lib/ci.yml
lib/build.yml
lib/src/
cad/ci.yml
cad/build.yml
cad/models/
tool/ci.yml
tool/build.yml
tool/src/
site/
```

The proposed optional roots.projects mapping in the central ci.yml identifies product roots by stable ID; branch and publication configuration remain central. Each local ci.yml owns its product profile and paths relative to that root. Each local build.yml selects tasks, not expanded inventories. Existing SCPF/catalog tooling must be adapted to receive the project root and shared repository context. Do not copy separate CI engines into the roots.

```yaml
roots:
  modules: modules
  output: build
  projects:
    lib: lib
    cad: cad
    tool: tool
```

A root-local change selects its project; shared configuration, infrastructure or unknown path changes select all. Full permanent qualification selects all unless an explicitly qualified reuse rule applies. Isolate durable output under build/<scope>/<project>/; single-root repositories retain build/<scope>/. Site routes are derived from scope and project without duplicating styles or publishing each root independently. A failed root must not overwrite previously accepted evidence or block collection of other independent results. Shared qualification rules determine aggregate acceptance.

The candidate CI root planner is implemented in [modules/ci](../../../modules/ci/README.md). Local product execution, dependency-aware selection, parallel scheduling, durable build output and Hugo integration remain open; the fixture does not yet demonstrate real CAD execution.

The [project host-test entrypoint](ci.md#project-host-tests) executes the selected host-test plan in one runner. The output directories and selection rules above apply to the actual batch results.
