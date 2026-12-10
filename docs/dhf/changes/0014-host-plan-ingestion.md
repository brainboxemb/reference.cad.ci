# Host plan ingestion — issue #9

Consume the real host plan produced by issue #7 without reconstructing the decisions. Reuse bounded receipt archive transport. Validate exact run source and internally consistent root/host-check decisions, configuration and matrix digest. Record producer-reported plan, configuration and planning duration in the same readable run directory. Keep full coverage and task results explicitly missing. No permanent branch writes or raw logs. Independent acceptance uses the existing real planning artifact from run 48569491099/1.

Observed: 36 reference tests and 7 independent live checks passed. See [verification](../verification/output-infrastructure.md) for exact identities and artifact links.
