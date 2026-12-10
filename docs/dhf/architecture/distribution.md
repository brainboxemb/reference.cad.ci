# Implementation ownership and distribution

Direction agreed with the owner: develop and test the actual reusable software inside this reference repository. Publish a versioned immutable reference snapshot and copy only from that snapshot, not directly from an active source branch.

## Ownership

- Reference: implementation source, module-local documentation, unit tests, common workflows, configuration examples, Hugo styles/layouts and release evidence.
- Independent test repository: executable acceptance scenarios against an exact reference revision and the distributable snapshot, including live GitHub lifecycle and publication behavior.
- Templates: acceptance of reusable infrastructure in each applicable repository profile before product adoption.
- Consumers: their own tested copy, product-specific configuration, product tasks, generated evidence and release decisions.
- Meta repositories: shared engineering and documentation guidance.

## Versioned snapshot

A reference release is an immutable distribution snapshot with a single reference version. Proposed release naming: semantic version and Git tag, for example v1.0.0. This is an example, not an accepted release.

```mermaid
flowchart TD
    A[Reference development] --> B[Tested source candidate]
    B --> C[Assemble versioned snapshot]
    C --> D[Test exact snapshot bytes]
    D -->|Independent acceptance passes| E[Publish immutable reference release]
    E --> F[Copy selected files to templates]
    F --> G[Template Integration Tests]
    G --> H[Copy to product consumer]
    H --> I[Consumer Integration Tests]
```

All distributable text files that safely support comments carry the same reference version in a format-appropriate provenance header, for example:

```python
# Reference: brainboxemb/reference.cad.ci
# Reference-Version: 1.0.0
```

YAML and TOML use comments; Markdown and HTML use HTML comments; CSS uses block comments. Preserve required shebangs, encoding declarations, front matter and syntax-specific placement. Do not insert comments into strict JSON, binary assets or formats that cannot represent them safely. Such files have explicit version and path entries in the snapshot manifest; never change their format to add a marker.

The snapshot includes a machine-readable manifest recording its reference version, tested source commit, relative paths and SHA-256 hashes of the final distributed bytes, including any inserted version headers. The manifest does not hash itself recursively. The tag and release evidence bind the manifest to the accepted snapshot. Test the exact stamped files before release; do not modify an accepted snapshot or reuse its version for different bytes. A new accepted release gets a new version. Version headers establish origin, not local integrity: compare hashes to detect local edits. No per-file version counter is required.

## Snapshot update action

The independent test repository owns a manually dispatched GitHub Action named Update reference snapshot (see [test issue #1](https://github.com/brainboxemb/reference.cad.ci.test/issues/1)). Input: explicit published reference version, never a moving source branch. Download the matching release archive and manifest, verify version and all distributed hashes, copy only the selected reference-owned paths and record the version. Preserve independent tests, local configuration and the updater itself. Repeating an identical update must be a no-op; invalid or corrupt snapshots fail before writes.

The action prepares one update commit/PR; acceptance runs against the locally copied files. Integration remains subject to the merge policy. Account for GitHub token permissions and event-trigger semantics so required tests cannot be skipped. Keep workflows thin and reuse the copy/verification operation rather than introducing a synchronization service. The test repository exercises pre-release candidates separately from published snapshot updates; the first published snapshot must already have independent acceptance evidence.

## Consumer adoption

Copy the applicable tested source files, including their module tests and documentation, from the published snapshot. The consumer must execute its local CI without fetching the current reference branch, a live service, submodule or separately installed reference tool. Keep product-specific configuration and source outside the copied implementation boundary. Preserve reference headers; record snapshot version, copied file set and any approved local adaptations. An audit can group files by reference version and compare the bytes with the matching snapshot. A local adaptation does not become an official reference release.

Do not copy an untested draft into production. First test the reference and exact snapshot, prove independent acceptance, publish the snapshot, update the matching template, then adopt via a consumer PR and test the exact consumer revision. Changes to shared implementation go back to the reference, then through the same acceptance path. Audits identify drift; no automated overwrite of local consumer changes.

Avoid a new package manager, synchronization service or mandatory runtime dependency. A GitHub release containing the distribution archive and manifest is the proposed simple delivery mechanism; exact packaging implementation and selection rules remain to be tested.

The initial integrated candidate defines an explicit [distribution selection](../../../distribution/selection.json) of module source/tests/docs, common workflow templates, site fixture and root configuration example. The root ci.yml is a reference example, not authorization to overwrite consumer policy. The independent consumer assembles and installs the candidate into an isolated directory; mutating workflow activation and official version publication remain separate gates.

## Independent reference root

The owner selected `_local_root/` for the reference's own configuration, tools and tests. The active `.github/workflows/` files are reference-local orchestration, not distributed. Consumer workflows are maintained in `workflows/`. The explicit selection is a destination-to-source JSON map: the snapshot stores consumer paths, with `workflows/*.yml` relocated to `.github/workflows/*.yml`. Reference-local source files and `_local_root/` targets are rejected by the assembler. Legacy identity-path selections remain supported for regular files. The snapshot manifest continues to describe consumer bytes and paths; the exact source SHA binds the selection. The reference runs its tests without consuming its own snapshot.

## Branch-based reference acceptance

The independent test repository may test any explicitly selected branch of this reference repository. MAIN is the default reference target; resolve the selected branch once to its exact commit SHA at the start of each acceptance run, then use that SHA for every dependent job. Record both requested branch and resolved revision. Branch acceptance uses candidate source or an unpublished snapshot assembled from that exact source, never a moving reference within one run. The test repository owns its independent `_local_root/` runner and configuration; consumer lifecycle trials are isolated from that control infrastructure. Product/template consumers remain on explicit published versioned snapshots. Branch acceptance is not a release or authority to mutate product repositories.

Both reference repositories use issue-to-main development; dev/exp are optional test refs. Test an issue branch explicitly before integrating it; main is the default for subsequent acceptance runs. The distributed consumer ci.yml remains an integrated-profile example, not reference-local source policy.

## Executable inventory and independent snapshot checks

Issue #33 identified a missing dependency in the explicit selection: the run-evidence publisher imported a newly added module that was not distributed. All tracked Python source and test files under `modules/<id>/src/` and `modules/<id>/tests/` must be explicitly identity-mapped in the selection. Reference-local CI verifies the tracked inventory (not generated bytecode). Independent acceptance must run the existing module unit-test entrypoint on the exact stamped installed snapshot, using only copied module source paths and the existing runner environment, in addition to the manifest byte/hash and discovery checks. Selection remains explicit; no implicit distribution of arbitrary repository files. A successful source-only CI or snapshot hash check alone is not executable consumer acceptance. No official release until independent snapshot execution passes.
