"""Validate an exact hosted checkout and read its complete changed paths."""

from pathlib import Path
import re
import subprocess

from .roots import ConfigError, relative


_SHA = re.compile(r"[0-9a-f]{40}")
_PR_ACTIONS = {"opened", "synchronize", "reopened", "ready_for_review",
               "converted_to_draft"}


def resolve(root: Path, event_name: str, event: dict, *, event_sha: str,
            repository_id: int, source_ref: str) -> dict:
    """Resolve source identity and comparison evidence without product work."""
    root = root.resolve()
    event_sha = _required_sha(event_sha, "event")
    repository_id = _positive_id(repository_id, "repository")
    if _positive_id(_mapping(_mapping(event).get("repository")).get("id"),
                    "event repository") != repository_id:
        raise ConfigError("event repository identity mismatch")
    if event_name not in {"pull_request", "push", "workflow_dispatch"}:
        raise ConfigError("unsupported event for change planning")
    checkout = _checkout(root)
    result = {
        "event": event_name, "action": None, "repository_id": repository_id,
        "source_repository_id": repository_id, "source_branch": None,
        "target_branch": None, "draft": None, "event_sha": event_sha,
        "checkout_sha": checkout, "source_sha": checkout, "target_sha": None,
        "comparison_base": None, "comparison_head": None,
        "changed_paths": None, "comparison_reason": None,
    }
    if event_name == "pull_request":
        _pull_request(root, event, source_ref, result)
    else:
        _branch_event(root, event, source_ref, result)
    if _checkout(root) != checkout:
        raise ConfigError("checkout changed during change planning")
    return result


def _pull_request(root, event, source_ref, result):
    row = _mapping(event.get("pull_request"))
    head, base = _mapping(row.get("head")), _mapping(row.get("base"))
    number = _positive_id(event.get("number"), "PR number")
    if (_positive_id(row.get("number"), "PR identity") != number
            or source_ref != f"refs/pull/{number}/merge"
            or _positive_id(_mapping(base.get("repo")).get("id"), "base repository")
            != result["repository_id"]):
        raise ConfigError("PR event identity mismatch")
    action, draft = event.get("action"), row.get("draft")
    if not isinstance(action, str) or action not in _PR_ACTIONS or type(draft) is not bool:
        raise ConfigError("invalid PR action or draft state")
    head_sha = _required_sha(head.get("sha"), "PR head")
    base_sha = _required_sha(base.get("sha"), "PR base")
    result.update(
        action=action, draft=draft, source_sha=head_sha, target_sha=base_sha,
        source_repository_id=_positive_id(_mapping(head.get("repo")).get("id"),
                                         "head repository"),
        source_branch=_branch(root, head.get("ref")),
        target_branch=_branch(root, base.get("ref")),
    )
    checkout = result["checkout_sha"]
    if checkout == head_sha:
        try:
            bases = _git(root, "merge-base", "--all", base_sha, head_sha).decode().split()
        except (OSError, subprocess.CalledProcessError):
            result["comparison_reason"] = "PR_MERGE_BASE_UNAVAILABLE"
            return
        if len(bases) != 1:
            result["comparison_reason"] = "PR_MERGE_BASE_AMBIGUOUS"
            return
        _compare(root, result, _required_sha(bases[0], "merge base"), checkout,
                 "PR_HEAD_MERGE_BASE")
    elif checkout == result["event_sha"]:
        try:
            parents = _git(root, "rev-list", "--parents", "-n1", checkout).decode().split()
        except (OSError, subprocess.CalledProcessError) as exc:
            raise ConfigError("cannot verify PR merge parents") from exc
        if parents != [checkout, base_sha, head_sha]:
            raise ConfigError("PR merge parents differ from event base/head")
        _compare(root, result, base_sha, checkout, "PR_MERGE_PARENTS")
    else:
        raise ConfigError("checkout does not match PR head or event SHA")


def _branch_event(root, event, source_ref, result):
    if not isinstance(source_ref, str) or not source_ref.startswith("refs/heads/"):
        raise ConfigError("expected branch event ref")
    branch = _branch(root, source_ref.removeprefix("refs/heads/"))
    if result["checkout_sha"] != result["event_sha"]:
        raise ConfigError("checkout does not match event SHA")
    result["source_branch"] = branch
    if result["event"] == "workflow_dispatch":
        if event.get("ref") not in (branch, source_ref):
            raise ConfigError("dispatch branch differs from event ref")
        result["comparison_reason"] = "MANUAL_DISPATCH"
        return
    if (event.get("ref") != source_ref
            or _required_sha(event.get("after"), "push after") != result["event_sha"]):
        raise ConfigError("push source differs from event identity")
    before = event.get("before")
    if not _valid_sha(before):
        result["comparison_reason"] = "PUSH_BEFORE_UNAVAILABLE"
        return
    try:
        _git(root, "merge-base", "--is-ancestor", before, result["checkout_sha"])
    except subprocess.CalledProcessError as exc:
        result["comparison_reason"] = ("PUSH_BEFORE_NOT_ANCESTOR" if exc.returncode == 1
                                       else "PUSH_BEFORE_UNAVAILABLE")
        return
    except OSError:
        result["comparison_reason"] = "PUSH_BEFORE_UNAVAILABLE"
        return
    _compare(root, result, before, result["checkout_sha"], "PUSH_ANCESTOR")


def _compare(root, result, base, head, reason):
    result.update(comparison_base=base, comparison_head=head)
    try:
        output = _git(root, "diff", "--no-ext-diff", "--no-renames",
                      "--name-only", "-z", base, head, "--")
    except (OSError, subprocess.CalledProcessError):
        result["comparison_reason"] = "DIFF_UNAVAILABLE"
        return
    result.update(changed_paths=_paths(output), comparison_reason=reason)


def _paths(output):
    if not output:
        return []
    if not output.endswith(b"\0"):
        raise ConfigError("incomplete Git path inventory")
    try:
        paths = output[:-1].decode("utf-8").split("\0")
    except UnicodeError as exc:
        raise ConfigError("unrepresentable changed path") from exc
    for path in paths:
        relative(path)
    return sorted(set(paths))


def _checkout(root):
    try:
        top = Path(_git(root, "rev-parse", "--show-toplevel").decode().rstrip("\r\n"))
        if top.resolve() != root:
            raise ConfigError("change planning requires a Git checkout root")
        return _required_sha(_git(root, "rev-parse", "HEAD").decode().strip(), "checkout")
    except (OSError, UnicodeError, subprocess.CalledProcessError) as exc:
        raise ConfigError("cannot read exact Git checkout") from exc


def _branch(root, value):
    if not isinstance(value, str) or not value or value.startswith("refs/"):
        raise ConfigError("invalid event branch")
    try:
        _git(root, "check-ref-format", "refs/heads/" + value)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise ConfigError("invalid event branch") from exc
    return value


def _mapping(value):
    if not isinstance(value, dict):
        raise ConfigError("invalid event object")
    return value


def _positive_id(value, label):
    if type(value) is not int or value < 1:
        raise ConfigError(f"invalid {label} ID")
    return value


def _required_sha(value, label):
    if not _valid_sha(value):
        raise ConfigError(f"invalid {label} SHA")
    return value


def _valid_sha(value):
    return isinstance(value, str) and _SHA.fullmatch(value) is not None and value != "0" * 40


def _git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], stderr=subprocess.DEVNULL)
