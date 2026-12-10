# Producer receipt ingestion — issue #9

Next bounded slice: consume the exact run-attempt artifact from the previous pilot. Validate unique name, run/repository/head identity, size, SHA-256, strict archive and JSON schema. Preserve original event and configuration as producer-reported; do not claim independent qualification or execute PR content. Missing/rejected receipts preserve partial records. No persistent LOG ref or raw-log retention change. Acceptance: unit negatives and live prior receipt retrieval in the independent test repository.

Observed: 29 reference tests and 6 independent live checks passed; see the exact run/artifact records in [verification](../verification/output-infrastructure.md). The collector is read-only and the record remains partial. No raw bytes or durable LOG branch.
