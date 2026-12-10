# Output architecture review — issue #9

The owner requested a design-first correction: BUILD, DOC, PAGES and retained logs, with visible configuration, decisions, execution handling and timings. This documentation change defines system responsibilities, interfaces, proposed physical layout, collection/failure/security behavior, configuration ownership and independent acceptance requirements. Existing CBPF evidence/doc projection and catalog performance/history are the implementation baselines.

No software, GitHub workflow or generated ref is changed by this PR. Proposed choices still requiring review: scoped generated branch naming, one protected LOG branch, compact indefinitely retained records and pilot 90-day raw log artifacts, shared run-evidence owner, exact schema and collector authorization. Existing open PRs require reconciliation before implementation. Stop expanding product execution until the output design is accepted and a bounded infrastructure pilot is planned.
