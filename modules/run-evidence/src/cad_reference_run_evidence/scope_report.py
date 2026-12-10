"""Summarize observed LOG performance, separately for every archive scope.

All measurements are GitHub API observations, not producer task timings.
Read one validated local archive commit; do not make API or Git ref writes.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import statistics

from .archive import LocalArchive, _entry_scope, _json, _LIMIT
from .health import inspect_archive
from .record import EvidenceError, positive, repository_name


_METRICS = (
    "wall_proxy_seconds", "run_queue_seconds", "job_count",
    "job_elapsed_sum_seconds", "job_queue_sum_seconds",
)
_REFERENCE_STATES = {"available", "expired", "missing", "rejected", "unavailable"}
_CONTEXTS = {"main", "dev", "exp", "test", "other"}


def _duration(value):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise EvidenceError("invalid archived timing measurement")
    return value


def _context(manifest):
    context = manifest["context"]
    if isinstance(context, str) and context.startswith("pr_"):
        return "pr"
    return context if isinstance(context, str) and context in _CONTEXTS else "other"


def _sample(manifest, timing, results):
    """Use only the declared measurement bases and complete job inventories."""
    if (not isinstance(timing, dict) or not isinstance(results, dict)
            or timing.get("schema") != 1 or results.get("schema") != 1
            or results.get("github_conclusion") != manifest["conclusion"]):
        raise EvidenceError("inconsistent archived timing or result schema")
    jobs = timing.get("jobs")
    result_jobs = results.get("jobs")
    complete = results.get("jobs_inventory_complete")
    sum_complete = timing.get("job_sum_complete")
    if (not isinstance(jobs, list) or not isinstance(result_jobs, list)
            or any(not isinstance(row, dict) for row in jobs + result_jobs)
            or type(complete) is not bool or type(sum_complete) is not bool
            or type(timing.get("jobs_total_observed")) is not int
            or len(jobs) != timing["jobs_total_observed"]
            or [row.get("id") for row in jobs] != [row.get("id") for row in result_jobs]):
        raise EvidenceError("inconsistent archived job inventory")
    wall = _duration(timing.get("wall_seconds"))
    if wall is not None and timing.get("wall_basis") != "completed_attempt_updated_at_proxy":
        raise EvidenceError("unexpected archived wall time basis")
    elapsed = [_duration(row.get("elapsed_seconds")) for row in jobs]
    queues = [_duration(row.get("queue_seconds")) for row in jobs]
    total = _duration(timing.get("job_sum_seconds"))
    if sum_complete and (not complete or not jobs or None in elapsed or total != sum(elapsed)):
        raise EvidenceError("inconsistent complete job duration sum")
    ref = manifest.get("diagnostic_artifact")
    if ref is None:
        availability = "not-recorded"
    elif isinstance(ref, dict) and ref.get("availability") in _REFERENCE_STATES:
        availability = ref["availability"]
    else:
        raise EvidenceError("invalid archived diagnostic reference")
    return {
        "run_id": manifest["run_id"], "attempt": manifest["attempt"],
        "context": _context(manifest), "conclusion": manifest["conclusion"],
        "wall_proxy_seconds": wall,
        "run_queue_seconds": _duration(timing.get("queue_seconds")),
        "job_count": len(jobs) if complete else None,
        "job_elapsed_sum_seconds": total if sum_complete else None,
        "job_queue_sum_seconds": sum(queues) if complete and jobs and None not in queues else None,
        "reference_availability_at_collection": availability,
    }


def _statistics(rows, field):
    values = [row[field] for row in rows if row[field] is not None]
    return {"samples": len(values), "missing": len(rows) - len(values),
            "min": min(values) if values else None,
            "median": statistics.median(values) if values else None,
            "max": max(values) if values else None}


def _group(rows):
    return {"attempts": len(rows),
            "metrics": {field: _statistics(rows, field) for field in _METRICS}}


def scope_report(archive, repository, repository_id):
    """Return statistics without mixing scopes, contexts or conclusions."""
    repository_name(repository)
    positive(repository_id)
    if not archive.scopes:
        raise EvidenceError("performance report requires reviewed archive scopes")
    commit, index, manifests, invalid, unexpected = inspect_archive(
        archive, repository, repository_id)
    if invalid or unexpected:
        raise EvidenceError("performance report requires intact archive")
    rows_by_scope = {scope: [] for scope in sorted(set(archive.scopes.values()))}
    for key, manifest in sorted(manifests.items()):
        entry = index["runs"][key]
        scope = _entry_scope(entry["path"], key)
        timing = _json(archive._blob(commit, entry["path"] + "/timing.json", _LIMIT))
        results = _json(archive._blob(commit, entry["path"] + "/results.json", _LIMIT))
        rows_by_scope[scope].append(_sample(manifest, timing, results))
    scopes = {}
    for scope, rows in rows_by_scope.items():
        rows.sort(key=lambda row: (row["run_id"], row["attempt"]))
        grouped = {}
        for row in rows:
            grouped.setdefault((row["context"], row["conclusion"]), []).append(row)
        scopes[scope] = {
            "attempts": len(rows),
            "conclusions": dict(sorted(Counter(row["conclusion"] for row in rows).items())),
            "reference_availability_at_collection": dict(sorted(Counter(
                row["reference_availability_at_collection"] for row in rows).items())),
            "groups": [{"context": context, "conclusion": conclusion, **_group(group)}
                       for (context, conclusion), group in sorted(grouped.items())],
            "records": rows,
        }
    return {
        "schema": 1, "kind": "log-scope-performance",
        "repository": repository, "repository_id": repository_id,
        "archive_commit": commit, "archive_records": len(index["runs"]),
        "measurement_basis": {
            "wall_proxy_seconds": "GitHub run_started_at to completed attempt updated_at (proxy)",
            "run_queue_seconds": "original run creation to start; unknown for reruns",
            "job_count": "complete observed GitHub job inventory, not distinct machines",
            "job_elapsed_sum_seconds": "sum of complete GitHub job elapsed intervals, not wall time",
            "job_queue_sum_seconds": "sum of complete GitHub job creation-to-start intervals",
            "diagnostic_artifact": "reference availability at collection, not current availability",
        },
        "not_measured": ["producer-phase-timing", "runner-setup-time", "LOG-collection-duration"],
        "scopes": scopes,
    }


def markdown(report):
    """Render a compact human-readable view of the same grouped samples."""
    lines = ["# LOG performance by scope", "",
             f"Archive commit: `{report['archive_commit'] or 'empty'}`.",
             f"Archived attempts: {report['archive_records']}.", "",
             "All durations are seconds. Wall is an API completion proxy. "
             "Job sums are not wall time. Cells show median [min–max], known/total samples.",
             "Producer phase timing, runner setup and LOG collection duration are not measured here.", ""]

    def cell(metric, total):
        if not metric["samples"]:
            return f"— (0/{total})"
        return (f"{metric['median']:g} [{metric['min']:g}–{metric['max']:g}] "
                f"({metric['samples']}/{total})")

    for scope, summary in report["scopes"].items():
        lines.extend([f"## {scope}", "", f"Archived attempts: {summary['attempts']}.", "",
                      "| Context | Conclusion | Attempts | Wall proxy | Run queue | Jobs | Job elapsed sum | Job queue sum |",
                      "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
        for group in summary["groups"]:
            total = group["attempts"]
            values = [group["context"], group["conclusion"], str(total)]
            values.extend(cell(group["metrics"][field], total) for field in _METRICS)
            lines.append("| " + " | ".join(values) + " |")
        if not summary["groups"]:
            lines.append("| — | — | 0 | — | — | — | — | — |")
        lines.extend(["", "Diagnostic reference observations: " + (
            ", ".join(f"{key}: {value}" for key, value in
                      summary["reference_availability_at_collection"].items()) or "none") + ".", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--repository-id", required=True, type=int)
    parser.add_argument("--archive-scope", action="append", required=True)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    archive = LocalArchive(args.archive, scopes=args.archive_scope)
    report = scope_report(archive, args.repository, args.repository_id)
    print(markdown(report) if args.format == "markdown" else json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
