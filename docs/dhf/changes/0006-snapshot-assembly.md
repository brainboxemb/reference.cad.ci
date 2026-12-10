# Snapshot assembly — issue #5

Candidate local release module. Assemble an explicit set of tracked regular files from one exact commit, stamp comment-capable files, retain strict-format bytes, record hashes and modes, and verify an immutable deterministic archive. Scope excludes publishing releases, installing consumer files or enabling mutating workflows. Tests use the existing unittest standard and a real temporary Git repository. The archive format and selection remain candidate until independent acceptance. No reference release exists.
