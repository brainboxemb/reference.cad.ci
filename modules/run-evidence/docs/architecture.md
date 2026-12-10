# Run evidence implementation

The [LOG design](../../../docs/dhf/architecture/run-evidence.md) defines behavior and ownership. This page maps that design to code.

| Source | Responsibility |
| --- | --- |
| [github.py](../src/cad_reference_run_evidence/github.py) | Read one run attempt, its jobs and artifacts |
| [record.py](../src/cad_reference_run_evidence/record.py) | Validate identity and create the run record |
| [capture.py](../src/cad_reference_run_evidence/capture.py) | Capture exact producer checkout and configuration identity |
| [receipt.py](../src/cad_reference_run_evidence/receipt.py) | Validate bounded artifact content |
| [host_plan.py](../src/cad_reference_run_evidence/host_plan.py) | Read a producer's host-test plan |
| [job_results.py](../src/cad_reference_run_evidence/job_results.py) | Read Scenario plans and task results |
| [artifact_reference.py](../src/cad_reference_run_evidence/artifact_reference.py) | Identify the current run's diagnostic artifact |
| [archive.py](../src/cad_reference_run_evidence/archive.py) | Append records to a local Git archive |
| [publish.py](../src/cad_reference_run_evidence/publish.py) | Collect public metadata and append through a Git lease |

The read-only command is `python -m cad_reference_run_evidence`. The completion workflow uses `python -m cad_reference_run_evidence.publish` with the exact repository, run ID, attempt and collector revision. Publication requires the trusted completion event. Unit tests cover invalid identities, missing data, artifact validation, repeat collection and concurrent append. No historical scan or recovery command is provided.
