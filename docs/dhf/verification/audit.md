# Standard repository audit

Record target repository, branch, exact SHA, reference revision, profile, reviewer, evidence, observed result, impact and corrective action. Results: PASS, FAIL, NOT APPLICABLE (justify), NOT VERIFIED. Do not infer success from filenames or screenshots alone.

| ID | Area | Required evidence |
|---|---|---|
| AUD-01 | Repository structure | Ownership and navigation; no competing authorities |
| AUD-02 | Agent instructions/skills | Readable entrypoint, discoverable tasks, exact context revision and retrieval cost |
| AUD-03 | CI and selection | Draft/Ready/Permanent, parallel tasks, docs-only and failing gate |
| AUD-04 | Merge policy | Allowed/denied routes, authority, exact head, conflict recovery |
| AUD-05 | Cleanup | Merged squash, open/reused branch, protected ref, fork, idempotency |
| AUD-06 | Publication | MAIN/TEST/DEV/EXP independent; stale/failing/concurrent cases |
| AUD-07 | Hugo | Desktop/mobile light/dark screenshots, links and layout |
| AUD-08 | Performance/cost | Comparable run timings, job time, invocations and resource cost |
| AUD-09 | Security | Least privilege, untrusted PR isolation, protected publication |
| AUD-10 | Reuse/drift | Pinned reference, justified exceptions, no duplicated mechanism |
| AUD-11 | Releases | Exact qualified source, immutable tag and evidence |
| AUD-12 | Run evidence | Exact run/attempt, configuration, decisions, timings, failure/cancellation, completeness, retention and safe retrieval |
| AUD-13 | Independent outputs | BUILD, DOC, PAGES and LOG ownership, exact upstream identity, independent refresh and failure isolation |

Perform static inspection first, run cheapest reliable checks, then live acceptance in isolated test repository. Report failures separately from unverified cases. Do not mark reference or consumers compliant before evidence exists.
