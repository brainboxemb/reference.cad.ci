# Implementation ownership and distribution

Direction agreed with the owner: develop and test the actual reusable software inside this reference repository. Publish a versioned immutable reference snapshot and copy only from that snapshot, not directly from an active source branch.

## Ownership

- Reference: implementation source, module-local documentation, unit tests, common workflows, configuration examples, Hugo styles/layouts and release evidence.
- Independent test repository: executable acceptance scenarios against an exact reference revision and the distributable snapshot, including live GitHub lifecycle and publication behavior.
- Templates: acceptance of reusable infrastructure in each applicable repository profile before product adoption.
- Consumers: their own qualified copy, product-specific configuration, product tasks, generated evidence and release decisions.
- Meta repositories: shared engineering and documentation guidance.

## Versioned snapshot

A reference release is an immutable distribution snapshot with a single reference version. Proposed release naming: semantic version and Git tag, for example v1.0.0. This is an example, not an accepted release.

```mermaid
flowchart TD
    A[Reference development] --> B[Qualified source candidate]
    B --> C[Assemble versioned snapshot]
    C --> D[Qualify exact snapshot bytes]
    D -->|Independent acceptance passes| E[Publish immutable reference release]
    E --> F[Copy selected files to templates]
    F --> G[Template qualification]
    G --> H[Copy to product consumer]
    H --> I[Consumer qualification]
```

All distributable text files that safely support comments carry the same reference version in a format-appropriate provenance header, for example:

```python
# Reference: brainboxemb/reference.cad.ci
# Reference-Version: 1.0.0
```

YAML and TOML use comments; Markdown and HTML use HTML comments; CSS uses block comments. Preserve required shebangs, encoding declarations, front matter and syntax-specific placement. Do not insert comments into strict JSON, binary assets or formats that cannot represent them safely. Such files have explicit version and path entries in the snapshot manifest; never change their format to add a marker.

The snapshot includes a machine-readable manifest recording its reference version, qualified source commit, relative paths and SHA-256 hashes of the final distributed bytes, including any inserted version headers. The manifest does not hash itself recursively. The tag and release evidence bind the manifest to the accepted snapshot. Qualify the exact stamped files before release; do not modify an accepted snapshot or reuse its version for different bytes. A new accepted release gets a new version. Version headers establish origin, not local integrity: compare hashes to detect local edits. No per-file version counter is required.

## Consumer adoption

Copy the applicable qualified source files, including their module tests and documentation, from the published snapshot. The consumer must execute its local CI without fetching the current reference branch, a live service, submodule or separately installed reference tool. Keep product-specific configuration and source outside the copied implementation boundary. Preserve reference headers; record snapshot version, copied file set and any approved local adaptations. An audit can group files by reference version and compare the bytes with the matching snapshot. A local adaptation does not become an official reference release.

Do not copy an unqualified draft into production. First qualify the reference and exact snapshot, prove independent acceptance, publish the snapshot, update the matching template, then adopt via a consumer PR and qualify the exact consumer revision. Changes to shared implementation go back to the reference, then through the same acceptance path. Audits identify drift; no automated overwrite of local consumer changes.

Avoid a new package manager, synchronization service or mandatory runtime dependency. A GitHub release containing the distribution archive and manifest is the proposed simple delivery mechanism; exact packaging implementation and selection rules remain to be qualified.
