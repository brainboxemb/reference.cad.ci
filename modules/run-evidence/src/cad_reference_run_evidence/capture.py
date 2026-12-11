"""Capture the original GitHub event and checked-out configuration identities.

Only explicit fields are emitted. Never retain the event payload or environment.
This is a producer receipt, not a resolved plan or a qualification decision.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess

from .record import EvidenceError, _sha, positive, repository_name


_PATH = re.compile(r"[A-Za-z0-9._/-]+")
_MAX_CONFIG = 1024 * 1024
_MAX_EVENT = 16 * 1024 * 1024


def capture(repo, env, event, paths):
    repo = repo.resolve()
    head = _git(repo, "rev-parse", "HEAD").decode().strip()
    tree = _git(repo, "rev-parse", "HEAD^{tree}").decode().strip()
    receipt = event_identity(env, event, head=head, tree=tree)
    receipt["requested_configuration"] = configuration_identity(repo, paths, source_sha=head)
    receipt["effective_configuration"] = None
    receipt["effective_configuration_reason"] = "RESOLUTION_OWNED_BY_CI"
    return receipt


def event_identity(env, event, *, head, tree):
    """Distinguish event SHA, source checkout, PR head/base and workflow revision."""
    repo = repository_name(env.get("GITHUB_REPOSITORY"))
    repo_id = _integer(env, "GITHUB_REPOSITORY_ID")
    run_id = _integer(env, "GITHUB_RUN_ID")
    attempt = _integer(env, "GITHUB_RUN_ATTEMPT")
    head = _required_sha(head, "checkout")
    tree = _required_sha(tree, "checkout tree")
    event_sha = _required_sha(env.get("GITHUB_SHA"), "event")
    workflow_sha = _required_sha(env.get("GITHUB_WORKFLOW_SHA"), "workflow")
    workflow_ref = env.get("GITHUB_WORKFLOW_REF", "")
    if not re.fullmatch(re.escape(repo) + r"/\.github/workflows/[a-z0-9][a-z0-9_-]*\.ya?ml@refs/[^\r\n]+", workflow_ref):
        raise EvidenceError("invalid workflow reference")
    if event.get("repository", {}).get("id") != repo_id:
        raise EvidenceError("event repository identity mismatch")
    kind = env.get("GITHUB_EVENT_NAME")
    if kind not in {"pull_request", "push", "workflow_dispatch"}:
        raise EvidenceError("unsupported event for producer pilot")
    pr = None
    checkout_basis = "event-sha"
    if kind == "pull_request":
        row = event.get("pull_request") or {}
        source, base = row.get("head") or {}, row.get("base") or {}
        number = positive(event.get("number"))
        if row.get("number") != number or (base.get("repo") or {}).get("id") != repo_id:
            raise EvidenceError("PR event identity mismatch")
        if not source.get("ref") or not base.get("ref"):
            raise EvidenceError("missing PR event branch")
        source_sha = _required_sha(source.get("sha"), "PR head")
        base_sha = _required_sha(base.get("sha"), "PR base")
        source_repo_id = positive((source.get("repo") or {}).get("id"))
        if head == source_sha:
            checkout_basis = "pr-head"
        elif head == event_sha:
            checkout_basis = "event-merge"
        else:
            raise EvidenceError("checkout does not match PR event head or event SHA")
        pr = {"number": number, "head_ref": source["ref"], "head_sha": source_sha,
              "head_repository_id": source_repo_id, "base_ref": base["ref"], "base_sha": base_sha}
    elif head != event_sha:
        raise EvidenceError("checkout does not match event SHA")
    return {
        "schema": 1, "kind": "producer-receipt", "repository": repo,
        "repository_id": repo_id, "run_id": run_id, "attempt": attempt,
        "event": kind, "event_sha": event_sha, "source_ref": env.get("GITHUB_REF"),
        "checkout_sha": head, "checkout_tree": tree, "checkout_basis": checkout_basis,
        "workflow_ref": workflow_ref, "workflow_sha": workflow_sha, "pr": pr,
    }


def configuration_identity(repo: Path, paths, *, source_sha):
    """Hash explicitly requested tracked regular configuration files."""
    source_sha = _required_sha(source_sha, "configuration source")
    rows, seen = [], set()
    for path in paths:
        if not isinstance(path, str) or not _PATH.fullmatch(path):
            raise EvidenceError("invalid configuration path")
        relative = PurePosixPath(path)
        if (relative.is_absolute() or relative.as_posix() != path or
                not relative.parts or any(p in {".", ".."} or p.casefold() == ".git"
                                          for p in relative.parts) or path in seen):
            raise EvidenceError("unsafe or duplicate configuration path")
        seen.add(path)
        target = repo
        for part in relative.parts:
            target = target / part
            if target.is_symlink():
                raise EvidenceError("symlink configuration path")
        entry = _git(repo, "ls-tree", "-z", source_sha, "--", path)
        expected = re.fullmatch(rb"(100644|100755) blob ([0-9a-f]{40})\t" +
                                re.escape(path.encode()) + rb"\x00", entry)
        if expected is None or not target.is_file():
            raise EvidenceError("configuration is not a tracked regular file")
        size = int(_git(repo, "cat-file", "-s", expected[2].decode()).strip())
        if size > _MAX_CONFIG or target.stat().st_size != size:
            raise EvidenceError("configuration size mismatch or bound exceeded")
        committed = _git(repo, "cat-file", "blob", expected[2].decode())
        if target.read_bytes() != committed:
            raise EvidenceError("configuration differs from checked-out source")
        rows.append({"path": path, "source_sha": source_sha, "size": size,
                     "sha256": hashlib.sha256(committed).hexdigest()})
    return sorted(rows, key=lambda row: row["path"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", type=Path, default=Path("."))
    parser.add_argument("--config", action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    event_path = Path(os.environ["GITHUB_EVENT_PATH"])
    if event_path.stat().st_size > _MAX_EVENT:
        raise EvidenceError("event exceeds size bound")
    event = json.loads(event_path.read_text(encoding="utf-8"))
    receipt = capture(args.repository_root, os.environ, event, args.config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(args.output)


def _integer(env, key):
    value = env.get(key)
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]*", value):
        raise EvidenceError(f"missing or invalid {key}")
    return positive(int(value))


def _required_sha(value, label):
    result = _sha(value)
    if result is None:
        raise EvidenceError(f"invalid {label} identity")
    return result


def _git(repo, *args):
    try:
        return subprocess.run(["git", "-C", str(repo), *args], check=True,
                              capture_output=True).stdout
    except (OSError, subprocess.SubprocessError):
        raise EvidenceError("unable to read exact Git source") from None


if __name__ == "__main__":
    main()
