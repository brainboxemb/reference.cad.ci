"""Recover explicitly requested completed attempts in a disposable local LOG archive.

No remote push, workflow trigger, or product execution. A fresh health check
and complete public job inventory are required before the first append.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import time

from .archive import LocalArchive
from .github import GitHub
from .health import health_report
from .publish import append_metadata, collect_public, require_collector_checkout
from .record import EvidenceError


_MAX_RECOVERY = 10


def recover_local(archive, client, repository, repository_id, run_ids, revision):
    """Plan, collect and append a bounded batch; preserve finalized identities."""
    if not isinstance(archive, LocalArchive):
        raise EvidenceError("recovery requires a local bare archive")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise EvidenceError("invalid collector revision")
    started = time.monotonic()
    report = health_report(archive, client, repository, repository_id, run_ids)
    if report["recovery_blocked"]:
        raise EvidenceError("LOG health check blocks recovery")
    missing = [row for row in report["attempts"] if row["status"] == "missing"]
    if len(missing) > _MAX_RECOVERY:
        raise EvidenceError("recovery exceeds ten missing attempts; select a smaller batch")
    planned = time.monotonic()
    candidates = []
    for row in missing:
        records = collect_public(client, repository, row["run_id"], row["attempt"])
        manifest = records["manifest.json"]
        if (manifest["repository_id"] != repository_id
                or any(manifest[key] != row[key] for key in
                       ("run_id", "attempt", "head_sha", "workflow_path", "conclusion"))
                or archive.scopes.get(manifest["workflow_path"]) != row["scope"]
                or not records["results.json"]["jobs_inventory_complete"]):
            raise EvidenceError("missing attempt changed or job inventory is incomplete")
        candidates.append((row, records))
    collected = time.monotonic()
    if archive.head() != report["archive_commit"]:
        raise EvidenceError("archive changed during recovery planning; inspect again")
    appended = []
    failed = None
    for row, records in candidates:
        try:
            result = append_metadata(archive, records, revision)
        except EvidenceError:
            # Earlier appends are durable local commits, not rolled back.
            failed = {"run_id": row["run_id"], "attempt": row["attempt"]}
            break
        appended.append({"run_id": row["run_id"], "attempt": row["attempt"],
                         "scope": row["scope"], **result})
    return {"schema": 1, "kind": "local-log-recovery", "repository": repository,
            "status": "failed" if failed else "completed",
            "initial_commit": report["archive_commit"], "final_commit": archive.head(),
            "planned_attempts": len(candidates), "appended": appended,
            "failed_attempt": failed, "timing": {
                "health_seconds": planned - started,
                "collection_seconds": collected - planned,
                "append_seconds": time.monotonic() - collected}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--repository-id", required=True, type=int)
    parser.add_argument("--archive-scope", action="append", required=True)
    parser.add_argument("--run-id", action="append", required=True, type=int)
    parser.add_argument("--collector-revision", required=True)
    args = parser.parse_args()
    require_collector_checkout(args.collector_revision)
    archive = LocalArchive(args.archive, scopes=args.archive_scope)
    client = GitHub(args.repository, os.environ.get("GH_TOKEN"))
    result = recover_local(archive, client, args.repository, args.repository_id,
                           args.run_id, args.collector_revision)
    print(json.dumps(result, sort_keys=True, indent=2))
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
