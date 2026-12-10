# Reference release module architecture

Candidate; source assembly, archive verification and local installation only. System distribution requirements: [distribution](../../../docs/dhf/architecture/distribution.md).

SCPF's release workflow owns exact source and durable build validation, command parsing and GitHub release publication. The existing [release module](https://github.com/brainboxemb/lib.py.solidcraft.forge/tree/92a32a8d08ae7dd50579a19f72edfaf21c3ce5f9/modules/release) is the baseline for the later publication gate. Product-specific library release validation is not a reusable snapshot assembler.

| Component | Responsibility |
|---|---|
| [snapshot.py](../src/cad_reference_release/snapshot.py) | Exact tracked blobs, format-safe markers, manifest, deterministic archive and strict verification |
| [install.py](../src/cad_reference_release/install.py) | Verified local copy, ownership preflight and installed version record |
| [__main__.py](../src/cad_reference_release/__main__.py) | CLI for assembly and verification |
| [test_snapshot.py](../tests/test_snapshot.py) | Unit tests and temporary Git repository integration |

Inputs: exact commit SHA, explicit tracked file selection, numeric reference version. Outputs: versioned ZIP with reference-manifest.json, source commit, version, path, mode, size and SHA-256 per distributed file. Git reads the commit, not the working tree; no network or publication side effects. Regular files only, deterministic ordering, timestamps and stored bytes. The archive refuses overwrite. Verify the complete member set, metadata and hashes before consumer copy. Non-commentable files retain original bytes. Manifest integrity checks are not a signature; trust the immutable release and independently qualified archive identity. A published asset hash and acceptance evidence must be bound to the release before adoption.

```mermaid
flowchart TD
    A[Exact source commit + explicit paths] --> B[Read tracked blobs]
    B --> C[Insert format-safe version headers]
    C --> D[Hash final bytes]
    D --> E[Assemble ZIP and manifest]
    E --> F[Verify entire archive]
    F --> G[Independent qualification of exact archive]
    G --> H[Future authorized release gate]
```

Open: accepted file selection, independent archive acceptance, live consumer update workflow, GitHub release asset binding, immutable tag verification and authorized publication. Current format supports stable MAJOR.MINOR.PATCH versions. No draft or prerelease version syntax is accepted yet. Limits: 64 MiB per file, 256 MiB total; no reason to expand before observed need.

## Consumer copy

Verify the complete archive, select explicit paths, reject symlinks, unowned conflicting files, locally modified or missing previously installed files, and silent changes to the owned path set. Record installed version, source and per-file hashes in `.reference/installed.json`. Repeated identical installation is a no-op. Unselected paths are never touched. Preflight runs before writes; individual replacements are atomic, not the complete update. The update action must work in a disposable checkout and must not commit a failed or partially applied update. The updater and independent fixtures are locally owned.
