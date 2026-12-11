"""Normalize observed GitHub metadata without inventing producer evidence."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tempfile


_REPO = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*")
_WORKFLOW = re.compile(r"\.github/workflows/([a-z0-9][a-z0-9_-]*)\.ya?ml")
_SHA = re.compile(r"[0-9a-f]{40}")
_STATES = {"success", "failure", "cancelled", "skipped", "timed_out",
           "action_required", "neutral", "stale", "startup_failure"}
_LANES = {"main", "dev", "exp"}


class EvidenceError(ValueError):
    """Invalid or inconsistent run evidence."""


def normalize(repository, run_id, attempt, run, jobs, *, raw_logs, jobs_complete=True):
    """Produce the first read-only schema-1 archive candidate.

    No product acceptance, producer configuration or selection is inferred.
    """
    repository_name(repository)
    positive(run_id)
    positive(attempt)
    owner = _object(run.get("repository"))
    repo_id = positive(owner.get("id"))
    if (owner.get("full_name") != repository or run.get("id") != run_id
            or run.get("run_attempt") != attempt or run.get("status") != "completed"
            or run.get("conclusion") not in _STATES or _sha(run.get("head_sha")) is None):
        raise EvidenceError("completed attempt identity mismatch")
    match = _WORKFLOW.fullmatch(run.get("path") or "")
    if match is None:
        raise EvidenceError("unsupported workflow path")
    workflow = match[1]
    context, pr, association = _context(run, repo_id)
    start = run.get("run_started_at")
    basis = "run_started_at"
    if utc(start) is None:
        # created_at belongs to the original run; do not use it for a rerun.
        start = run.get("created_at") if attempt == 1 else None
        basis = "created_at" if utc(start) is not None else "unknown"
    if utc(start) is None:
        start = None
    end = run.get("updated_at")
    # GitHub's completed-attempt API has updated_at, not a dedicated completed_at.
    # Expose its role as a completion proxy, not a measured exact end timestamp.
    elapsed = seconds(start, end)
    if basis != "run_started_at":
        elapsed = None
    stamp = utc(start).strftime("%Y%m%dT%H%M%SZ") if start else "unknown-time"
    duration = f"{int(elapsed + 0.5):04d}s" if elapsed is not None else "unknown-duration"
    name = f"{stamp}_{duration}_{context}_{workflow}_{run_id}_a{attempt}"
    rows, seen = [], set()
    for job in jobs:
        job_id = positive(job.get("id"))
        if (job_id in seen or job.get("run_id") != run_id
                or job.get("run_attempt") != attempt):
            raise EvidenceError("job attempt identity mismatch")
        seen.add(job_id)
        started, completed, created = (job.get(k) for k in
                                       ("started_at", "completed_at", "created_at"))
        rows.append({
            "id": job_id, "status": job.get("status"), "conclusion": job.get("conclusion"),
            "created_at": created, "started_at": started, "completed_at": completed,
            "elapsed_seconds": seconds(started, completed),
            "queue_seconds": seconds(created, started),
        })
    rows.sort(key=lambda row: row["id"])
    durations = [row["elapsed_seconds"] for row in rows if row["elapsed_seconds"] is not None]
    job_sum = sum(durations) if durations else None
    missing = ["configuration", "plan", "decisions", "producer-results", "task-spans",
               "tested-tree", "workflow-revision"]
    if run.get("event") in {"pull_request", "pull_request_target"}:
        missing.append("original-pr-event-base")
    if not jobs_complete:
        missing.append("complete-job-inventory")
    if not raw_logs.get("observed"):
        missing.append("raw-log-observation")
    # Raw bytes are deliberately not retained by this pilot, even when observed.
    missing.append("retained-raw-logs")
    manifest = {
        "schema": 1, "kind": "run-evidence", "repository": repository,
        "repository_id": repo_id, "run_id": run_id, "attempt": attempt,
        "run_url": f"https://github.com/{repository}/actions/runs/{run_id}/attempts/{attempt}",
        "display_name": name, "workflow": workflow, "workflow_path": run["path"],
        "event": run.get("event"), "head_ref": run.get("head_branch"),
        "head_sha": run["head_sha"], "base_ref": None, "base_sha": None,
        "pr_association": association,
        "pr_number": pr, "context": context, "tested_tree": None,
        "scope": context if context in _LANES else None,
        "conclusion": run["conclusion"], "completeness": "partial",
        "missing": missing, "collector_revision": None,
        "naming": {"timestamp_basis": basis,
                   "duration_basis": "completed_attempt_updated_at_proxy" if elapsed is not None else "unknown"},
    }
    timing = {
        "schema": 1, "attempt_started_at": start, "timestamp_basis": basis,
        "attempt_updated_at": end, "wall_seconds": elapsed,
        "wall_basis": manifest["naming"]["duration_basis"],
        "queue_seconds": seconds(run.get("created_at"), start)
        if attempt == 1 and basis == "run_started_at" else None,
        "job_sum_seconds": job_sum, "jobs_with_duration": len(durations),
        "jobs_total_observed": len(rows),
        "job_sum_complete": jobs_complete and len(durations) == len(rows) and bool(rows),
        "jobs": rows, "task_spans": None,
    }
    unavailable = {"schema": 1, "availability": "not-collected",
                   "reason": "PRODUCER_INSTRUMENTATION_NOT_IMPLEMENTED"}
    results = {
        "schema": 1, "github_conclusion": run["conclusion"],
        "jobs_inventory_complete": jobs_complete,
        "jobs": [{"id": row["id"], "status": row["status"],
                  "conclusion": row["conclusion"]} for row in rows],
        "producer_results": None, "raw_logs": raw_logs,
    }
    return {
        "manifest.json": manifest, "configuration.json": unavailable,
        "plan.json": unavailable, "decisions.json": unavailable,
        "timing.json": timing, "results.json": results,
    }


def write_candidate(root: Path, records: dict, collector_revision: str) -> Path:
    """Stage an immutable local candidate, not an accepted LOG ref."""
    if _sha(collector_revision) is None:
        raise EvidenceError("collector requires exact source revision")
    manifest = dict(records["manifest.json"], collector_revision=collector_revision)
    name = manifest["display_name"]
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise EvidenceError("candidate root must be a regular directory")
    destination = root / name
    # No update or overwrite of existing records by this read-only pilot.
    if destination.exists() or destination.is_symlink():
        raise EvidenceError("candidate already exists")
    payloads = {path: _encoded(value) for path, value in records.items()
                if path != "manifest.json"}
    timing = records["timing.json"]
    summary = (
        f"# {name}\n\n"
        f"GitHub conclusion: **{manifest['conclusion']}**. Evidence: **partial**.\n\n"
        f"Run: {manifest['run_id']}, attempt {manifest['attempt']}.\n\n"
        f"Wall duration (API completion proxy): {timing['wall_seconds']} s; "
        f"observed job duration sum: {timing['job_sum_seconds']} s "
        "(parallel jobs overlap).\n\n"
        f"Producer receipt: {manifest.get('producer_receipt', {}).get('availability', 'not-requested')}. "
        f"Host plan: {manifest.get('host_plan', {}).get('availability', 'not-requested')}. "
        "Full effective configuration, full plan coverage and task results remain incomplete. "
        "Raw logs are not retained by this pilot. This is diagnostic evidence, not product acceptance.\n"
    )
    payloads["summary.md"] = summary.encode()
    manifest["files"] = [{"path": path, "size": len(data),
                          "sha256": hashlib.sha256(data).hexdigest()}
                         for path, data in sorted(payloads.items())]
    with tempfile.TemporaryDirectory(prefix=".run-evidence-", dir=root) as temp:
        stage = Path(temp) / "record"
        stage.mkdir()
        for path, data in payloads.items():
            (stage / path).write_bytes(data)
        (stage / "manifest.json").write_bytes(_encoded(manifest))
        stage.rename(destination)
    return destination


def repository_name(value):
    if not isinstance(value, str) or not _REPO.fullmatch(value):
        raise EvidenceError("invalid repository")
    return value


def positive(value):
    if type(value) is not int or value < 1:
        raise EvidenceError("expected positive integer identity")
    return value


def utc(value):
    if not isinstance(value, str):
        return None
    try:
        time = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return time.astimezone(timezone.utc) if time.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def seconds(start, end):
    a, b = utc(start), utc(end)
    return (b - a).total_seconds() if a is not None and b is not None and b >= a else None


def _sha(value):
    return value if isinstance(value, str) and _SHA.fullmatch(value) else None


def _object(value):
    return value if isinstance(value, dict) else {}


def _context(run, repo_id):
    """Use GitHub's run-linked PR association for naming, never qualification.

    GitHub updates the associated PR head and base after subsequent pushes.
    The number is diagnostic; those mutable SHAs are not the event snapshot.
    """
    if run.get("event") in {"pull_request", "pull_request_target"}:
        head_repo = _object(run.get("head_repository")).get("id")
        candidates = []
        for pr in run.get("pull_requests") or []:
            head, base = _object(pr.get("head")), _object(pr.get("base"))
            if (type(pr.get("number")) is int and pr["number"] > 0
                    and head.get("ref") == run.get("head_branch")
                    and _object(base.get("repo")).get("id") == repo_id
                    and type(head_repo) is int
                    and _object(head.get("repo")).get("id") == head_repo):
                candidates.append(pr)
        if len(candidates) == 1:
            pr = candidates[0]
            base, head = pr["base"], pr["head"]
            association = {
                "basis": "current_github_run_pr_association",
                "number": pr["number"], "head_sha": _sha(head.get("sha")),
                "base_ref": base.get("ref"), "base_sha": _sha(base.get("sha")),
                "head_matches_attempt": head.get("sha") == run.get("head_sha"),
            }
            return f"pr_{pr['number']}", pr["number"], association
        return "pr_unknown", None, None
    # TEST is not inferred from arbitrary dispatch inputs or source branch names.
    if run.get("event") in {"push", "workflow_dispatch"} and run.get("head_branch") in _LANES:
        return run["head_branch"], None, None
    return "other", None, None


def _encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode()
