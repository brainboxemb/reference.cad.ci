# Versioned distribution snapshot

Owner direction: publish the reference and add a reference version to each distributed file; consumers copy from a published snapshot rather than from the active repository branch.

Candidate design: one immutable release version, format-safe version headers, a manifest for every distributed file (including formats without comments), qualified source commit and hashes of final bytes. Independent acceptance must verify the assembled snapshot before publication. Semantic versioning and GitHub release archive are proposed implementation choices. No release created and no consumer updated.

Acceptance: identical version markers in distributable comment-capable files; no syntax changes to non-commentable formats; complete file/hash coverage; exact snapshot qualification; no mutable release replacement; offline consumer operation; auditable local deviations.
