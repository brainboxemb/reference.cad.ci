# Implementation ownership and distribution

Direction agreed with the owner: develop and test the actual reusable software inside this reference repository. Prefer copying qualified source into consumer repositories; the reference must not become documentation-only. Detailed copy mechanics remain open until the initial executable baseline qualifies.

## Ownership

- Reference: implementation source, module-local documentation, unit tests, common workflows, configuration examples, Hugo styles/layouts and release evidence.
- Independent test repository: executable acceptance scenarios against an exact reference revision, including live GitHub lifecycle and publication behavior.
- Templates: acceptance of reusable infrastructure in each applicable repository profile before product adoption.
- Consumers: their own qualified copy, product-specific configuration, product tasks, generated evidence and release decisions.
- Meta repositories: shared engineering and documentation guidance.

## Distribution baseline

Copy the applicable qualified source files, including their module tests and documentation, at an immutable accepted reference revision. The consumer must be able to execute its local CI without fetching the current reference branch, a live service, submodule or separately installed reference tool. Keep product-specific configuration and source outside the copied implementation boundary. Record source revision, copied file set and any approved local adaptations. The exact manifest format and whether a small copy/compare utility is worth maintaining are not yet decided.

Do not copy an unqualified draft into production. First qualify the reference, prove independent acceptance, update the matching template, then adopt via a consumer PR and qualify the exact consumer revision. Changes to shared implementation go back to the reference, then through the same acceptance path. Audits identify drift; no automated overwrite of local consumer changes.

Avoid a new package manager, synchronization service or mandatory runtime dependency. Evaluate copying costs (review effort, divergence, CI and agent retrieval costs) against alternative mechanisms only if evidence shows the straightforward approach is insufficient.
