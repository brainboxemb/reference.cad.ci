# Scenario completion collection

Extend the existing reviewed completion-event and API path allowlist to Scenario CI. The LOG listener remains on trusted MAIN; exact repository/run/attempt binding, collector pinning and public metadata restrictions are unchanged. Unit Tests exercise both accepted paths and reject LOG and Pages paths. No arbitrary producer code or task artifact executes in LOG.
