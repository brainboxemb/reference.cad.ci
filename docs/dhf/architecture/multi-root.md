# Product roots

The same CI implementation supports one or more product roots.

## Single root

A consumer with a product profile uses its own ci.yml and build.yml. No parent configuration is needed.

```yaml
schema: 1
profile: library
roots:
  source: src
  tests: tests
```

Its build.yml selects the tasks. The host-test planner identifies this project as `default`. Output is written to `build/<scope>/`. Existing single-root configurations without a profile retain their legacy behavior.

## Multiple roots

The repository ci.yml defines product root IDs and shared branch and output policy. Each local ci.yml defines the profile and product paths. Each local build.yml selects work, not an expanded inventory.

```yaml
schema: 1
roots:
  modules: modules
  output: build
  projects:
    lib: lib
    cad: cad
    tool: tool
```

The root mapping is validated before execution. Paths must be contained in the repository; product roots cannot overlap each other or shared infrastructure. A change inside a product root selects that root; a shared or unknown path selects all roots. An explicit full request (changed paths unavailable or None) selects all roots. An explicit verified empty changed-path list selects no roots, including a standalone consumer; the decision is ROOT_UNCHANGED. The CI caller must request full tests where required by policy.

## Execution and outputs

Use the [project host-test entrypoint](ci.md#project-host-tests) for either layout. It resolves the configured tests, records the plan and runs the selected projects on one runner. Independent test failures do not skip later projects.

Multi-root output uses `build/<scope>/<project>/`. Single-root output omits the project directory. Generated output is not tracked product source. A failed result must not replace accepted published output. Publication and the remaining product adapters are separate work. See [output architecture](outputs.md).
