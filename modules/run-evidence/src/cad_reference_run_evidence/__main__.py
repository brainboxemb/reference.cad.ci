"""Collect an exact completed attempt into a local diagnostic record."""

import argparse
import os
from pathlib import Path

from .github import GitHub
from .receipt import ingest
from .host_plan import ingest_plan
from .job_results import ingest_job
from .record import EvidenceError, normalize, write_candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--attempt", type=int, required=True)
    parser.add_argument("--collector-revision", required=True)
    parser.add_argument("--output", type=Path, default=Path("log"))
    parser.add_argument("--observe-logs", action="store_true")
    parser.add_argument("--collect-receipt", action="store_true")
    parser.add_argument("--collect-host-plan", action="store_true")
    parser.add_argument("--collect-job", action="store_true")
    args = parser.parse_args()
    client = GitHub(args.repository, os.environ.get("GH_TOKEN"))
    attempt = client.attempt(args.run_id, args.attempt)
    # Reject wrong identity before requesting further evidence.
    absent = {"observed": False, "retained": False, "reason": "NOT_REQUESTED"}
    normalize(args.repository, args.run_id, args.attempt, attempt, [],
              raw_logs=absent, jobs_complete=False)
    try:
        jobs = client.jobs(args.run_id, args.attempt)
        complete = True
    except EvidenceError:
        jobs, complete = [], False
    raw = client.observe_logs(args.run_id, args.attempt) if args.observe_logs else absent
    records = normalize(args.repository, args.run_id, args.attempt, attempt, jobs,
                        raw_logs=raw, jobs_complete=complete)
    if args.collect_receipt:
        try:
            artifact = client.receipt_artifact(attempt)
            if artifact is None:
                records["manifest.json"]["producer_receipt"] = {"availability": "missing"}
            else:
                ingest(records, attempt, artifact, client.download_receipt(artifact))
        except EvidenceError:
            records["manifest.json"]["producer_receipt"] = {
                "availability": "rejected-or-unavailable",
                "reason": "RECEIPT_VALIDATION_OR_RETRIEVAL_FAILED",
            }
    if args.collect_host_plan:
        try:
            artifact = client.receipt_artifact(attempt, kind="host-plan", owner="multi-root")
            if artifact is None:
                records["manifest.json"]["host_plan"] = {"availability": "missing"}
            else:
                ingest_plan(records, attempt, artifact, client.download_receipt(artifact))
        except EvidenceError:
            records["manifest.json"]["host_plan"] = {
                "availability": "rejected-or-unavailable",
                "reason": "HOST_PLAN_VALIDATION_OR_RETRIEVAL_FAILED",
            }
    if args.collect_job:
        try:
            ingest_job(records, attempt, jobs, client)
        except EvidenceError:
            records["manifest.json"]["job_plan"] = {"availability": "rejected-or-unavailable"}
    print(write_candidate(args.output, records, args.collector_revision))


if __name__ == "__main__":
    main()
