"""Allowlisted GitHub artifact metadata; never trust the producer's content."""
from __future__ import annotations

import re

from .record import EvidenceError, positive, utc
from .receipt import MAX_ARCHIVE


_KINDS = {".github/workflows/ci.yml": "acceptance-timing",
          ".github/workflows/scenario.yml": "scenario-suite"}


def artifact_reference(run, inventory):
    """Observe metadata for one reviewed artifact name, bound to this attempt.

    A digest identifies artifact bytes, not the truth or completeness of the
    producer's assertions. The Actions artifact API has no attempt field:
    require the expected name, exact run link and attempt creation interval.
    """
    base = _reference(run, "missing")
    kind = base["kind"]
    suffix = f"{positive(run['id'])}-{positive(run['run_attempt'])}"
    if kind == "scenario-suite":
        suffix = f"{run['id']}-a{run['run_attempt']}"
    expected = f"{kind}-{suffix}"
    if not isinstance(inventory, list) or any(not isinstance(a, dict) for a in inventory):
        return _reference(run, "rejected")
    matches = [a for a in inventory if a.get("name") == expected]
    if not matches:
        return base
    if len(matches) != 1:
        return _reference(run, "rejected")
    a = matches[0]
    wr = a.get("workflow_run")
    created, expires = utc(a.get("created_at")), utc(a.get("expires_at"))
    started, ended = utc(run.get("run_started_at")), utc(run.get("updated_at"))
    digest = a.get("digest")
    size = a.get("size_in_bytes")
    try:
        artifact_id = positive(a.get("id"))
    except EvidenceError:
        return _reference(run, "rejected")
    if (not isinstance(wr, dict)
            or wr.get("id") != run["id"]
            or wr.get("repository_id") != run["repository"]["id"]
            or wr.get("head_repository_id") != (run.get("head_repository") or {}).get("id")
            or wr.get("head_sha") != run["head_sha"]
            or wr.get("head_branch") != run.get("head_branch")
            or type(a.get("expired")) is not bool
            or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            or type(size) is not int or not 0 < size <= MAX_ARCHIVE
            or None in (created, expires, started, ended)
            or not started <= created <= ended or expires < created):
        return _reference(run, "rejected")
    return {**base, "availability": "expired" if a["expired"] else "available",
            "artifact_id": artifact_id, "digest": digest, "size_in_bytes": size,
            "created_at": created.isoformat().replace("+00:00", "Z"),
            "expires_at": expires.isoformat().replace("+00:00", "Z")}


def unavailable_reference(run):
    return _reference(run, "unavailable")


def _reference(run, availability):
    return {"kind": _KINDS[run["path"]], "availability": availability,
            "basis": "github-api-run-link-name-and-creation-window",
            "content_verified": False}
