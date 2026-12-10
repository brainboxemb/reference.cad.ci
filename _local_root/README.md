# Reference-local development infrastructure

This root owns the source repository's independent CI and tests. It is never included in the distribution snapshot. GitHub orchestration lives in `.github/workflows/`; consumer workflow sources live in `workflows/`. The local runner discovers Python source modules from their package metadata and runs unittest directly, without calling the distributed CI planner or installing a reference snapshot. The local Pages workflow verifies the four source fixtures without deployment.

The reference owner integrates the initial qualified DEV candidate through the GitHub PR bootstrap gate. Consumer merge, cleanup and LOG workflows are not installed as reference-local automation. A reference-local integration policy must not depend on a released consumer snapshot. No automatic write path is enabled by this change.
