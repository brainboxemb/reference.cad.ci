"""Read-only LOG health and bounded recovery planning for explicit run IDs."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time

from .archive import LocalArchive, _entry_scope
from .github import GitHub
from .publish import public_record
from .record import EvidenceError, positive, repository_name

_MAX_RUNS = 50
_MAX_ATTEMPTS = 20
_MAX_RECORDS = 2000


def inspect_archive(archive, repository, repository_id):
    """Validate the entire pinned archive, never modify the ref."""
    commit = archive.head()
    index = archive._index(commit, repository_id)
    if len(index["runs"]) > _MAX_RECORDS:
        raise EvidenceError("archive exceeds health check record limit")
    records, invalid = {}, []
    expected = {"index.json"} if commit else set()
    if commit and archive.scopes:
        expected.add("scope-map.json")
        expected.update(scope + "/index.json" for scope in archive.scopes.values())
    for key, entry in sorted(index["runs"].items()):
        try:
            manifest, contents = archive.read_record(commit, key, entry)
            if (manifest["repository"] != repository
                    or manifest.get("publication_profile") != "github-observed-metadata-only"):
                raise EvidenceError("record is not repository public metadata")
            if archive.scopes and not _entry_scope(entry["path"], key):
                raise EvidenceError("record has not been migrated")
            records[key] = manifest
            expected.update(entry["path"] + "/" + name for name in contents)
        except EvidenceError:
            invalid.append(key)
    # A corrupt record is already identified; only report extra inventory when
    # every indexed record could be validated, avoiding misleading duplicates.
    unexpected = False
    if commit and not invalid:
        actual = set(archive._git("ls-tree", "-r", "--name-only", commit).decode().splitlines())
        unexpected = actual != expected
    return commit, index, records, invalid, unexpected


def inspect_runs(client, repository, repository_id, scopes, run_ids, index, records):
    """Observe all attempts of the requested run IDs, not just latest outcomes."""
    rows = []
    for run_id in sorted(run_ids):
        try:
            latest = client.json(f"actions/runs/{run_id}")
            if (latest.get("id") != run_id
                    or (latest.get("repository") or {}).get("id") != repository_id
                    or (latest.get("repository") or {}).get("full_name") != repository):
                raise EvidenceError("run identity differs")
            count = positive(latest.get("run_attempt"))
            if count > _MAX_ATTEMPTS:
                raise EvidenceError("run exceeds attempt limit")
        except EvidenceError:
            rows.append({"run_id": run_id, "attempt": None, "status": "unavailable"})
            continue
        for number in range(1, count + 1):
            row = {"run_id": run_id, "attempt": number}
            key = f"{repository_id}/{run_id}/{number}"
            try:
                run = client.attempt(run_id, number)
                if (run.get("id") != run_id or run.get("run_attempt") != number
                        or (run.get("repository") or {}).get("id") != repository_id
                        or (run.get("repository") or {}).get("full_name") != repository):
                    raise EvidenceError("attempt identity differs")
                if run.get("path") not in scopes:
                    row["status"] = "ineligible"
                elif run.get("status") != "completed":
                    row["status"] = "pending"
                else:
                    observed = public_record(repository, run_id, number, run, [],
                                             jobs_complete=False)["manifest.json"]
                    row["scope"] = scopes[run["path"]]
                    row["conclusion"] = observed["conclusion"]
                    row["head_sha"] = observed["head_sha"]
                    row["workflow_path"] = observed["workflow_path"]
                    if key not in index["runs"]:
                        row["status"] = "missing"
                    elif key not in records:
                        row["status"] = "conflict"
                    else:
                        stored = records[key]
                        # PR association, timings and collector revision can change.
                        fields = ("repository_id", "run_id", "attempt", "head_sha",
                                  "workflow_path", "conclusion")
                        row["status"] = ("present" if all(stored[k] == observed[k] for k in fields)
                                         else "conflict")
            except EvidenceError:
                row["status"] = "unavailable"
            rows.append(row)
    return rows


def health_report(archive, client, repository, repository_id, run_ids):
    """Return observed integrity and a recovery plan, never an authorization."""
    repository_name(repository)
    positive(repository_id)
    ids = tuple(positive(run_id) for run_id in run_ids)
    if not ids or len(ids) > _MAX_RUNS or len(set(ids)) != len(ids):
        raise EvidenceError("expected 1 to 50 distinct run IDs")
    if not archive.scopes:
        raise EvidenceError("health check requires reviewed scope mapping")
    started = time.monotonic()
    commit, index, records, invalid, unexpected = inspect_archive(
        archive, repository, repository_id)
    archive_seconds = time.monotonic() - started
    rows = inspect_runs(client, repository, repository_id, archive.scopes,
                        ids, index, records)
    integrity = not invalid and not unexpected
    missing = [{"run_id": row["run_id"], "attempt": row["attempt"], "scope": row["scope"]}
               for row in rows if row["status"] == "missing"]
    blocked = not integrity or any(row["status"] in {"conflict", "unavailable"} for row in rows)
    return {"schema": 1, "kind": "log-health", "repository": repository,
            "repository_id": repository_id, "archive_commit": commit,
            "coverage": "explicit-run-ids", "requested_run_ids": sorted(ids),
            "archive_records": len(index["runs"]), "archive_integrity": integrity,
            "invalid_records": invalid, "unexpected_inventory": unexpected,
            "attempts": rows, "recovery_plan": [] if blocked else missing,
            "recovery_blocked": blocked,
            "timing": {"archive_seconds": archive_seconds,
                       "observation_seconds": time.monotonic() - started - archive_seconds}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--repository-id", required=True, type=int)
    parser.add_argument("--archive-scope", action="append", required=True)
    parser.add_argument("--run-id", action="append", required=True, type=int)
    args = parser.parse_args()
    archive = LocalArchive(args.archive, scopes=args.archive_scope)
    client = GitHub(args.repository, os.environ.get("GH_TOKEN"))
    print(json.dumps(health_report(archive, client, args.repository,
                                   args.repository_id, args.run_id), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
