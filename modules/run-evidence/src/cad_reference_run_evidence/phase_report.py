"""Read one archived diagnostic artifact as bounded, read-only phase evidence."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path

from .archive import LocalArchive, _entry_scope, _json
from .artifact_reference import artifact_reference
from .github import GitHub
from .job_results import ingest_suite
from .publish import public_record
from .receipt import _keys, _require, decode_archive
from .record import EvidenceError, _sha, positive, repository_name
from .scope_report import _sample


_STAGES = ("reference-selection", "snapshot-installation", "multi-root-and-projects",
           "scenario-verification", "scenario-suite", "run-evidence", "integrated-snapshot")
_REFERENCE_FIELDS = ("kind", "artifact_id", "digest", "size_in_bytes", "created_at", "expires_at")
_TRUST = "producer-reported-not-independent-verification"


def _duration(value):
    return type(value) in (float, int) and math.isfinite(value) and 0 <= value <= 86400


def validate_acceptance_timing(raw, artifact, run):
    """Validate the known own-CI timing schema; no arbitrary stage names."""
    row = decode_archive(raw, artifact["digest"], "acceptance-timing.json")
    _keys(row, "schema source_sha reference_sha elapsed_seconds stages")
    _require(type(row["schema"]) is int and row["schema"] == 1
             and row["source_sha"] == run["head_sha"] and _sha(row["reference_sha"]) is not None
             and _duration(row["elapsed_seconds"]), "invalid acceptance timing identity")
    stages = row["stages"]
    _require(isinstance(stages, list) and len(stages) == len(_STAGES),
             "invalid acceptance stage inventory")
    for stage, name in zip(stages, _STAGES):
        _keys(stage, "name status elapsed_seconds")
        _require(stage["name"] == name and stage["status"] in ("passed", "failed")
                 and _duration(stage["elapsed_seconds"]), "invalid acceptance stage timing")
    _require(math.fsum(s["elapsed_seconds"] for s in stages) <= row["elapsed_seconds"] + 1e-6,
             "acceptance stage sum exceeds total")
    return {"kind": "acceptance-timing", "trust": _TRUST, **row}


def _suite_timing(client, artifact, run, observed):
    # The existing reader validates the entire bounded suite, including
    # plans, source identity, task receipts and expected/actual conclusions.
    ingest_suite(observed, run, client, artifact)
    suite = observed["timing.json"]["suite"]
    _require(math.fsum(row[field] for row in suite["scenarios"]
                       for field in ("plan_seconds", "execution_seconds", "verification_seconds"))
             <= suite["elapsed_seconds"] + 1e-6, "scenario phase sum exceeds suite total")
    return {**suite, "trust": _TRUST}


def phase_report(archive, client, repository, repository_id, run_id, attempt):
    """Check selected archive record, current reference and bounded artifact bytes."""
    repository_name(repository)
    positive(repository_id)
    positive(run_id)
    positive(attempt)
    if not archive.scopes:
        raise EvidenceError("phase report requires reviewed archive scopes")
    commit = archive.head()
    index = archive._index(commit, repository_id)
    key = f"{repository_id}/{run_id}/{attempt}"
    if key not in index["runs"]:
        raise EvidenceError("attempt is not archived")
    entry = index["runs"][key]
    manifest, contents = archive.read_record(commit, key, entry)
    if (manifest["repository"] != repository
            or manifest.get("publication_profile") != "github-observed-metadata-only"
            or not _entry_scope(entry["path"], key)):
        raise EvidenceError("phase report requires scoped public metadata")
    result = {
        "schema": 1, "kind": "log-attempt-phase-report", "repository": repository,
        "repository_id": repository_id, "archive_commit": commit,
        "scope": _entry_scope(entry["path"], key),
        "observed_timing": _sample(manifest, _json(contents["timing.json"]),
                                   _json(contents["results.json"])),
        "reference": manifest.get("diagnostic_artifact"),
        "availability": "not-recorded", "producer_timing": None,
        "not_measured": ["runner-setup-time", "LOG-collection-duration"],
    }
    reference = result["reference"]
    if reference is None:
        return result
    if reference.get("availability") not in ("available", "expired"):
        result["availability"] = "not-available-at-collection"
        return result
    try:
        run = client.attempt(run_id, attempt)
        observed = public_record(repository, run_id, attempt, run, [], jobs_complete=False)
    except EvidenceError:
        result["availability"] = "unavailable"
        return result
    fields = ("repository_id", "run_id", "attempt", "head_sha", "workflow_path", "conclusion")
    if any(observed["manifest.json"][field] != manifest[field] for field in fields):
        result["availability"] = "conflict"
        return result
    try:
        inventory = client.artifacts(run)
        current = artifact_reference(run, inventory)
    except EvidenceError:
        result["availability"] = "unavailable"
        return result
    if current["availability"] not in ("available", "expired"):
        result["availability"] = current["availability"]
        return result
    if any(current.get(field) != reference.get(field) for field in _REFERENCE_FIELDS):
        result["availability"] = "conflict"
        return result
    if current["availability"] == "expired":
        result["availability"] = "expired"
        return result
    try:
        artifact, = [a for a in inventory if a.get("id") == current["artifact_id"]]
        if current["kind"] == "acceptance-timing":
            producer = validate_acceptance_timing(client.download_receipt(artifact), artifact, run)
        else:
            producer = _suite_timing(client, artifact, run, observed)
    except (EvidenceError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        result["availability"] = "rejected-or-unavailable"
        return result
    result.update(availability="producer-reported", producer_timing=producer)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--repository-id", required=True, type=int)
    parser.add_argument("--archive-scope", action="append", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    parser.add_argument("--attempt", required=True, type=int)
    args = parser.parse_args()
    archive = LocalArchive(args.archive, scopes=args.archive_scope)
    client = GitHub(args.repository, os.environ.get("GH_TOKEN"))
    print(json.dumps(phase_report(archive, client, args.repository, args.repository_id,
                                  args.run_id, args.attempt), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
