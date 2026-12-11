"""Publish the compact, GitHub-observed subset of run evidence.

A reviewed collector generates this projection directly from the Actions API.
Never copy producer-controlled configuration, arbitrary text, or raw logs
into a public ref. The local archive owner supplies append-only Git mechanics.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .archive import LocalArchive, scope_mapping
from .artifact_reference import artifact_reference, unavailable_reference
from .github import GitHub
from .job_results import ingest_job
from .record import EvidenceError, normalize, positive, repository_name, utc, write_candidate

_REF = "refs/heads/log"
_WORKFLOWS = {".github/workflows/ci.yml", ".github/workflows/scenario.yml"}
_SHA = re.compile(r"[0-9a-f]{40}")
_EVENT = {"pull_request", "pull_request_target", "push", "workflow_dispatch",
          "workflow_run", "schedule", "repository_dispatch", "issue_comment"}
_STATE = {"completed", "queued", "in_progress", "waiting", "pending", "requested"}
_OUTCOME = {"success", "failure", "cancelled", "skipped", "timed_out", "action_required",
            "neutral", "stale", "startup_failure"}


class RemoteArchive:
    """Append to one exact remote LOG ref with the CBPF lease pattern."""

    def __init__(self, remote, *, env=None, scopes=()):
        self.remote = remote
        self.env = env
        self.scopes = tuple(scopes)
        scope_mapping(self.scopes)
        if not isinstance(remote, str) or not remote or remote.startswith("-"):
            raise EvidenceError("invalid archive remote")

    def append(self, folder, *, retries=3):
        if type(retries) is not int or not 1 <= retries <= 5:
            raise EvidenceError("invalid retry limit")
        for _ in range(retries):
            with tempfile.TemporaryDirectory(prefix="log-publish-") as tmp:
                repo = Path(tmp) / "archive.git"
                init = subprocess.run(["git", "init", "--bare", "-q", str(repo)],
                                      env=self.env, capture_output=True, check=False)
                if init.returncode:
                    raise EvidenceError("cannot initialize temporary archive")
                parent = self._head(repo)
                if parent:
                    fetch = self._invoke(repo, "fetch", "--no-tags", self.remote,
                                         f"{_REF}:{_REF}")
                    if fetch.returncode:
                        raise EvidenceError("cannot fetch remote LOG ref")
                archive = LocalArchive(repo, scopes=self.scopes)
                if archive.head() != parent:
                    continue
                result = archive.append(folder)
                if result["status"] == "unchanged":
                    if self._head(repo) == parent:
                        return result
                    continue
                commit = result["commit"]
                push = self._invoke(repo, "push",
                                    f"--force-with-lease={_REF}:{parent or ''}",
                                    self.remote, f"{commit}:{_REF}")
                if not push.returncode:
                    return result
                if self._head(repo) == parent:
                    raise EvidenceError("remote LOG update denied or failed")
        raise EvidenceError("remote LOG ref moved too often; bounded retry exhausted")

    def _invoke(self, repo, *args):
        return subprocess.run(["git", "-C", str(repo), *args],
                              env=self.env, capture_output=True, check=False)

    def _head(self, repo):
        result = self._invoke(repo, "ls-remote", "--refs", self.remote, _REF)
        if result.returncode:
            raise EvidenceError("cannot read remote LOG ref")
        if not result.stdout:
            return None
        fields = result.stdout.decode("ascii").strip().split()
        if len(fields) != 2 or not _SHA.fullmatch(fields[0]) or fields[1] != _REF:
            raise EvidenceError("invalid remote LOG ref")
        return fields[0]


def collect_public(client, repository, run_id, attempt, *, collect_job=False,
                   collect_reference=False):
    """Retain the existing read-only collector interface."""
    metadata, diagnostics = collect_projections(
        client, repository, run_id, attempt, collect_job=collect_job,
        collect_reference=collect_reference)
    return diagnostics if diagnostics is not None else metadata


def collect_projections(client, repository, run_id, attempt, *, collect_job=False,
                        collect_reference=False):
    """Collect API metadata once and isolate any producer-controlled diagnostics."""
    run = client.attempt(positive(run_id), positive(attempt))
    if run.get("path") not in _WORKFLOWS:
        raise EvidenceError("workflow path is not eligible for LOG collection")
    # Validate attempt before asking for jobs.
    public_record(repository, run_id, attempt, run, [], jobs_complete=False)
    try:
        jobs = client.jobs(run_id, attempt)
        complete = True
    except EvidenceError:
        jobs, complete = [], False
    records = public_record(repository, run_id, attempt, run, jobs, jobs_complete=complete)
    inventory = None
    inventory_failed = False
    if collect_reference:
        try:
            inventory = client.artifacts(run)
            reference = artifact_reference(run, inventory)
        except EvidenceError:
            reference = unavailable_reference(run)
            inventory_failed = True
        records["manifest.json"]["diagnostic_artifact"] = reference
    diagnostics = None
    if collect_job and run["path"] == ".github/workflows/scenario.yml":
        diagnostics = deepcopy(records)
        try:
            if inventory_failed:
                raise EvidenceError("artifact inventory unavailable")
            if collect_reference:
                ingest_job(diagnostics, run, jobs, client, inventory=inventory)
            else:
                ingest_job(diagnostics, run, jobs, client)
        except EvidenceError:
            diagnostics = deepcopy(records)
            diagnostics["manifest.json"]["job_plan"] = {"availability": "rejected-or-unavailable"}
        diagnostics["manifest.json"]["publication_profile"] = "read-only-job-diagnostics"
    return records, diagnostics


def public_record(repository, run_id, attempt, run, jobs, *, jobs_complete=True):
    """Allowlist API values. No PR-supplied branch names or arbitrary messages."""
    records = normalize(repository, run_id, attempt, run, jobs,
                        raw_logs={"observed": False, "retained": False,
                                  "reason": "PUBLIC_METADATA_ONLY"},
                        jobs_complete=jobs_complete)
    manifest = records["manifest.json"]
    manifest["head_ref"] = None
    manifest["pr_association"] = None
    manifest["event"] = manifest["event"] if manifest["event"] in _EVENT else "other"
    for row in records["timing.json"]["jobs"] + records["results.json"]["jobs"]:
        if row["status"] not in _STATE:
            row["status"] = None
        if row["conclusion"] not in _OUTCOME:
            row["conclusion"] = None
    # Normalize timestamps to UTC or null, never retain arbitrary strings.
    timing = records["timing.json"]
    for row, fields in [(timing, ("attempt_started_at", "attempt_updated_at"))] + [
            (row, ("created_at", "started_at", "completed_at")) for row in timing["jobs"]]:
        for field in fields:
            value = utc(row[field])
            row[field] = value.isoformat().replace("+00:00", "Z") if value is not None else None
    # The source API timestamps, identities, numeric counts and known enums
    # remain. Producer receipt, configuration, decisions and logs stay out.
    manifest["publication_profile"] = "github-observed-metadata-only"
    return records


def append_metadata(publisher, metadata, revision):
    """Stage only the API-observed projection in a separate disposable directory."""
    if metadata["manifest.json"].get("publication_profile") != "github-observed-metadata-only":
        raise EvidenceError("only API-observed metadata can enter the public archive")
    with tempfile.TemporaryDirectory(prefix="log-public-") as tmp:
        folder = write_candidate(Path(tmp), metadata, revision)
        return publisher.append(folder)


def require_completion_event(env, event, repository, run_id, attempt, revision):
    """Bind the write request to the actual trusted workflow_run delivery."""
    if (env.get("GITHUB_EVENT_NAME") != "workflow_run"
            or env.get("GITHUB_REF") != "refs/heads/main"
            or env.get("GITHUB_REPOSITORY") != repository
            or env.get("GITHUB_WORKFLOW_REF") != repository + "/.github/workflows/log.yml@refs/heads/main"):
        raise EvidenceError("publication requires trusted main completion workflow")
    row = event.get("workflow_run") or {}
    if (event.get("action") != "completed" or row.get("status") != "completed"
            or row.get("id") != run_id or row.get("run_attempt") != attempt
            or row.get("path") not in _WORKFLOWS
            or (event.get("repository") or {}).get("full_name") != repository
            or (row.get("repository") or {}).get("full_name") != repository
            or not _SHA.fullmatch(revision)):
        raise EvidenceError("completion delivery does not match publication request")


def require_collector_checkout(revision):
    """The bootstrap checkout must actually be the reviewed reference revision."""
    result = subprocess.run(
        ["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode or result.stdout.strip() != revision:
        raise EvidenceError("collector checkout does not match pinned revision")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--attempt", type=int, required=True)
    parser.add_argument("--collector-revision", required=True)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--collect-job", action="store_true")
    parser.add_argument("--collect-artifact-reference", action="store_true")
    parser.add_argument("--archive-scope", action="append", default=[], metavar="WORKFLOW=PATH")
    parser.add_argument("--output", type=Path, default=Path("log"))
    args = parser.parse_args()
    repository = repository_name(args.repository)
    if repository != os.environ.get("GITHUB_REPOSITORY"):
        raise EvidenceError("collector may only target its own repository")
    # Validate delivery on the read-only pilot as well as future write-enabled runs.
    if args.publish or os.environ.get("GITHUB_EVENT_NAME") == "workflow_run":
        event_file = Path(os.environ["GITHUB_EVENT_PATH"])
        if event_file.stat().st_size > 16 * 1024 * 1024:
            raise EvidenceError("completion event exceeds size limit")
        require_completion_event(os.environ, json.loads(event_file.read_text(encoding="utf-8")),
                                 repository, args.run_id, args.attempt, args.collector_revision)
    require_collector_checkout(args.collector_revision)
    token = os.environ.get("GH_TOKEN")
    client = GitHub(repository, token)
    metadata, diagnostics = collect_projections(
        client, repository, args.run_id, args.attempt, collect_job=args.collect_job,
        collect_reference=args.collect_artifact_reference)
    records = diagnostics if diagnostics is not None else metadata
    folder = write_candidate(args.output, records, args.collector_revision)
    if not args.publish:
        print(folder)
        return
    # Use environment-based Git authorization; no token in URL or command line.
    import base64
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_COUNT="1",
               GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
               GIT_CONFIG_VALUE_0="AUTHORIZATION: basic " +
               base64.b64encode(("x-access-token:" + token).encode()).decode())
    publisher = RemoteArchive(f"https://github.com/{repository}.git", env=env,
                              scopes=args.archive_scope)
    result = append_metadata(publisher, metadata, args.collector_revision)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
