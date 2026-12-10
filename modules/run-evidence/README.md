# Run evidence

First read-only pilot for the [system run evidence architecture](../../docs/dhf/architecture/run-evidence.md). Collect one completed GitHub attempt using its exact run ID and attempt number. No product qualification, persistent LOG write, automatic collector, raw log retention or producer instrumentation yet.

[Module architecture](docs/architecture.md) · [Tests](tests/).

Set PYTHONPATH to modules/run-evidence/src and GH_TOKEN to an authorized read token. Run `python -m cad_reference_run_evidence --repository owner/name --run-id 123 --attempt 1 --collector-revision EXACT_SHA --output log --observe-logs`. The output is a partial local candidate; the optional raw-log observation computes a hash and byte count without persisting raw log contents.

Producer pilot: `python -m cad_reference_run_evidence.capture --config ci.yml --output log-producer/receipt.json` inside an exact GitHub checkout. Captures original event and configuration identities; no effective configuration or qualification claim. Collector ingestion is implemented with --collect-receipt; independent qualification of the reported event/configuration remains open.
