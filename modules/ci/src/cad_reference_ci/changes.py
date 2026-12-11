"""Validate an exact hosted checkout and read its complete changed paths."""

import hashlib
import json
from pathlib import Path
import re
import subprocess

from .roots import ConfigError, contained, relative


_MAX_EVENT_BYTES = 16 * 1024 * 1024
_MAX_CONFIG_BYTES = 1024 * 1024
_SHA = re.compile(r"[0-9a-f]{40}")
_PR_ACTIONS = {"opened", "synchronize", "reopened", "ready_for_review",
               "converted_to_draft"}


def resolve(root: Path, event_name: str, event: dict, *, event_sha: str,
            repository_id: int, source_ref: str, draft_feedback: bool = False,
            change_entries: bool = False, regular_first_parent: bool = False,
            require_pr_merge: bool = False) -> dict:
    """Resolve source identity and comparison evidence without product work."""
    if type(require_pr_merge) is not bool:
        raise ConfigError("invalid PR merge requirement")
    if type(change_entries) is not bool:
        raise ConfigError("invalid change entries request")
    if type(draft_feedback) is not bool:
        raise ConfigError("invalid draft feedback request")
    if type(regular_first_parent) is not bool:
        raise ConfigError("invalid regular first-parent request")
    if regular_first_parent and not change_entries:
        raise ConfigError("regular first-parent comparison requires change entries")
    root = root.resolve()
    event_sha = _required_sha(event_sha, "event")
    repository_id = _positive_id(repository_id, "repository")
    if _positive_id(_mapping(_mapping(event).get("repository")).get("id"),
                    "event repository") != repository_id:
        raise ConfigError("event repository identity mismatch")
    if not isinstance(event_name, str) or event_name not in {
            "pull_request", "push", "workflow_dispatch"}:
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
    if change_entries:
        result["change_entries"] = None
    if event_name == "pull_request":
        _pull_request(root, event, source_ref, result, require_pr_merge=require_pr_merge)
    else:
        _branch_event(root, event, source_ref, result)
    if draft_feedback:
        if result["event"] != "pull_request" or result["draft"] is not True:
            raise ConfigError("draft feedback requires a draft pull request")
        result["draft_comparison"] = _draft_comparison(root, event, result)
    if regular_first_parent:
        result["regular_first_parent"] = _regular_first_parent(root, result)
    if _checkout(root) != checkout:
        raise ConfigError("checkout changed during change planning")
    return result


def resolve_hosted(root: Path, env, *, draft_feedback: bool = False,
                   change_entries: bool = False,
                   regular_first_parent: bool = False, require_pr_merge: bool = False) -> dict:
    """Read the explicit hosted context and resolve its change evidence."""
    return resolve(root, **hosted_inputs(env), draft_feedback=draft_feedback,
                   change_entries=change_entries,
                   regular_first_parent=regular_first_parent, require_pr_merge=require_pr_merge)


def hosted_inputs(env) -> dict:
    """Read bounded event inputs shared by planning and isolated execution."""
    try:
        path = Path(env["GITHUB_EVENT_PATH"])
        with path.open("rb") as stream:
            data = stream.read(_MAX_EVENT_BYTES + 1)
        if len(data) > _MAX_EVENT_BYTES:
            raise ConfigError("hosted event exceeds size bound")
        event = json.loads(data)
        raw_id = env["GITHUB_REPOSITORY_ID"]
        if not re.fullmatch(r"[1-9][0-9]*", raw_id):
            raise ConfigError("invalid hosted repository ID")
        event_name = env["GITHUB_EVENT_NAME"]
        event_sha = env["GITHUB_SHA"]
        source_ref = env["GITHUB_REF"]
        repository_id = int(raw_id)
    except ConfigError:
        raise
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise ConfigError("cannot read hosted event context") from exc
    return {"event_name": event_name, "event": event, "event_sha": event_sha,
            "repository_id": repository_id, "source_ref": source_ref}


def require_clean_checkout(root: Path, sha: str) -> None:
    """Reject changed identity or a dirty worktree for composed planning."""
    root = root.resolve()
    try:
        if _checkout(root) != sha:
            raise ConfigError("checkout changed during consumer planning")
        if _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all",
                "--ignore-submodules=none"):
            raise ConfigError("consumer planning requires a clean checkout")
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ConfigError("cannot verify consumer checkout") from exc


def require_execution_checkout(root: Path, sha: str) -> None:
    """Require the fresh, fully visible checkout used by isolated execution."""
    require_clean_checkout(root, sha)
    try:
        index = _git(root, "ls-files", "-v", "-z")
        if (not index.endswith(b"\0")
                or any(not row.startswith(b"H ") for row in index.split(b"\0")[:-1])):
            raise ConfigError("isolated execution requires ordinary tracked index entries")
        if _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all",
                "--ignored=matching", "--ignore-submodules=none"):
            raise ConfigError("isolated execution requires a clean checkout without ignored files")
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ConfigError("cannot verify isolated execution checkout") from exc


def committed_entries(root: Path, sha: str, paths) -> dict:
    """Read exact tree entries for literal paths or directory prefixes."""
    sha = _required_sha(sha, "configuration source")
    names = sorted({relative(path).as_posix() for path in paths})
    if not names:
        raise ConfigError("empty configuration inventory")
    try:
        if _git(root, "cat-file", "-t", sha).strip() != b"commit":
            raise ConfigError("configuration source is not a commit")
        raw = _git(root, "--literal-pathspecs", "ls-tree", "-r", "-z",
                   sha, "--", *names)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ConfigError("cannot read committed configuration inventory") from exc
    return _tree_entries(raw)


def tracked_paths(root: Path, sha: str, prefix: str) -> list[str]:
    """List committed paths beneath a literal repository-relative prefix."""
    sha = _required_sha(sha, "configuration source")
    prefix = relative(prefix).as_posix()
    try:
        data = _git(root, "--literal-pathspecs", "ls-tree", "-r", "--name-only",
                    "-z", sha, "--", prefix)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ConfigError("cannot read committed configuration inventory") from exc
    return _paths(data)


def read_configuration_blob(root: Path, row, name: str) -> bytes:
    """Read bounded bytes from a committed regular configuration blob."""
    if row is None or row[0] not in ("100644", "100755") or row[1] != "blob":
        raise ConfigError(f"configuration is not a tracked regular file: {name}")
    try:
        size = int(_git(root, "cat-file", "-s", row[2]).strip())
        if not 0 <= size <= _MAX_CONFIG_BYTES:
            raise ConfigError(f"configuration size mismatch or bound exceeded: {name}")
        content = _git(root, "cat-file", "blob", row[2])
    except ConfigError:
        raise
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise ConfigError(f"cannot read committed configuration: {name}") from exc
    if len(content) != size:
        raise ConfigError(f"configuration size mismatch or bound exceeded: {name}")
    return content


def configuration_identity(root: Path, sha: str, paths) -> dict[str, str]:
    """Bind configuration to tracked regular files and exact committed bytes."""
    root = root.resolve()
    sha = _required_sha(sha, "configuration source")
    names = sorted({relative(path).as_posix() for path in paths})
    if not names:
        raise ConfigError("empty configuration inventory")
    try:
        entries = committed_entries(root, sha, names)
        identities = {}
        for name in names:
            target = contained(root, relative(name))
            row = entries.get(name)
            if not target.is_file():
                raise ConfigError(f"configuration is not a tracked regular file: {name}")
            committed = read_configuration_blob(root, row, name)
            if target.stat().st_size != len(committed):
                raise ConfigError(f"configuration size mismatch or bound exceeded: {name}")
            with target.open("rb") as stream:
                actual = stream.read(_MAX_CONFIG_BYTES + 1)
            if actual != committed:
                raise ConfigError(f"configuration differs from committed source: {name}")
            identities[name] = hashlib.sha256(committed).hexdigest()
    except ConfigError:
        raise
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise ConfigError("cannot bind committed configuration") from exc
    return identities


def require_configuration(root: Path, identities: dict[str, str]) -> None:
    """Recheck the bound configuration after planning without reading Git again."""
    for name, digest in identities.items():
        target = contained(root, relative(name))
        try:
            with target.open("rb") as stream:
                data = stream.read(_MAX_CONFIG_BYTES + 1)
        except OSError as exc:
            raise ConfigError(f"cannot recheck configuration: {name}") from exc
        if len(data) > _MAX_CONFIG_BYTES or hashlib.sha256(data).hexdigest() != digest:
            raise ConfigError(f"configuration changed during planning: {name}")


def validate_branch(root: Path, value: str) -> str:
    """Validate a Git branch name without resolving a moving ref."""
    if not isinstance(value, str) or not value or value.startswith("refs/"):
        raise ConfigError("invalid event branch")
    try:
        _git(root, "check-ref-format", "refs/heads/" + value)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise ConfigError("invalid event branch") from exc
    return value


def _pull_request(root, event, source_ref, result, *, require_pr_merge=False):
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
        source_branch=validate_branch(root, head.get("ref")),
        target_branch=validate_branch(root, base.get("ref")),
    )
    checkout = result["checkout_sha"]
    if checkout == head_sha:
        if require_pr_merge:
            raise ConfigError("verified PR merge checkout required")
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
            parents = _commit_parents(root, checkout)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise ConfigError("cannot verify PR merge parents") from exc
        if parents != [base_sha, head_sha]:
            raise ConfigError("PR merge parents differ from event base/head")
        _compare(root, result, base_sha, checkout, "PR_MERGE_PARENTS")
    else:
        raise ConfigError("checkout does not match PR head or event SHA")


def _draft_comparison(root, event, evidence):
    result = {"comparison_base": None, "comparison_head": None,
              "changed_paths": None, "comparison_reason": None}
    if "change_entries" in evidence:
        result["change_entries"] = None
    if evidence["action"] != "synchronize":
        result["comparison_reason"] = "DRAFT_INCREMENTAL_NOT_APPLICABLE"
        return result
    before = event.get("before")
    if _valid_sha(before):
        try:
            if _git(root, "cat-file", "-t", before).strip() == b"commit":
                _compare(root, result, before, evidence["source_sha"],
                         "PR_DRAFT_INCREMENTAL")
                return result
        except (OSError, subprocess.CalledProcessError):
            pass
    result["comparison_reason"] = "DRAFT_BEFORE_UNAVAILABLE"
    return result


def _branch_event(root, event, source_ref, result):
    if not isinstance(source_ref, str) or not source_ref.startswith("refs/heads/"):
        raise ConfigError("expected branch event ref")
    branch = validate_branch(root, source_ref.removeprefix("refs/heads/"))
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


def _regular_first_parent(root, evidence):
    """Report the common strict Git gate without applying product path rules."""
    entries = evidence["change_entries"]
    base, head = evidence["comparison_base"], evidence["comparison_head"]
    if entries is None or head != evidence["checkout_sha"]:
        return {"eligible": False, "reason": "COMPARISON_UNAVAILABLE"}
    if evidence["event"] == "pull_request" and base != evidence["target_sha"]:
        return {"eligible": False, "reason": "PR_TARGET_NOT_COMPARISON_BASE"}
    try:
        parent = _git(root, "rev-parse", "--verify", f"{head}^1").decode().strip()
    except (OSError, UnicodeError, subprocess.CalledProcessError):
        return {"eligible": False, "reason": "FIRST_PARENT_UNAVAILABLE"}
    if parent != base:
        return {"eligible": False, "reason": "COMPARISON_BASE_NOT_FIRST_PARENT"}
    if not entries:
        return {"eligible": False, "reason": "EMPTY_COMPARISON"}
    if any((row["status"], row["old_mode"], row["new_mode"]) not in
           {("A", "000000", "100644"), ("M", "100644", "100644")}
           for row in entries):
        return {"eligible": False, "reason": "NON_REGULAR_CHANGE"}
    return {"eligible": True, "reason": "REGULAR_FIRST_PARENT_CHANGES"}


def _commit_parents(root, checkout):
    # A shallow boundary affects traversal, not the actual commit headers.
    raw = _git(root, "cat-file", "commit", checkout)
    header, separator, _ = raw.partition(b"\n\n")
    if not separator:
        raise ConfigError("invalid commit object")
    return [line[7:].decode("ascii") for line in header.splitlines()
            if line.startswith(b"parent ")]


def _compare(root, result, base, head, reason):
    result.update(comparison_base=base, comparison_head=head)
    mode = ("--raw", "--no-abbrev") if "change_entries" in result else ("--name-only",)
    try:
        output = _git(root, "diff", "--no-ext-diff", "--no-renames",
                      "--ignore-submodules=none", *mode, "-z", base, head, "--")
    except (OSError, subprocess.CalledProcessError):
        result["comparison_reason"] = "DIFF_UNAVAILABLE"
        return
    if "change_entries" in result:
        entries = _raw_entries(output)
        result["change_entries"] = entries
        paths = [entry["path"] for entry in entries]
    else:
        paths = _paths(output)
    result.update(changed_paths=paths, comparison_reason=reason)


def _raw_entries(output):
    if not output:
        return []
    if not output.endswith(b"\0"):
        raise ConfigError("incomplete Git change inventory")
    records = output[:-1].split(b"\0")
    if len(records) % 2:
        raise ConfigError("incomplete Git change inventory")
    modes = {"000000", "100644", "100755", "120000", "160000"}
    entries = {}
    try:
        for header, raw_path in zip(records[::2], records[1::2]):
            old, new, old_oid, new_oid, status = header.decode("ascii").split()
            if not old.startswith(":"):
                raise ConfigError("invalid Git change header")
            old = old[1:]
            path = raw_path.decode("utf-8")
            relative(path)
            if (path in entries or old not in modes or new not in modes
                    or not _SHA.fullmatch(old_oid) or not _SHA.fullmatch(new_oid)
                    or (old == "000000") != (old_oid == "0" * 40)
                    or (new == "000000") != (new_oid == "0" * 40)
                    or status not in {"A", "D", "M", "T"}
                    or (old == "000000") != (status == "A")
                    or (new == "000000") != (status == "D")):
                raise ConfigError("invalid Git change inventory")
            entries[path] = {"path": path, "status": status,
                             "old_mode": old, "new_mode": new}
    except (ValueError, UnicodeError) as exc:
        raise ConfigError("invalid Git change inventory") from exc
    return [entries[path] for path in sorted(entries)]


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


def _tree_entries(output):
    if output and not output.endswith(b"\0"):
        raise ConfigError("incomplete Git tree inventory")
    entries = {}
    try:
        for record in output.split(b"\0")[:-1]:
            header, raw_name = record.split(b"\t", 1)
            mode, kind, oid = header.decode("ascii").split()
            name = raw_name.decode("utf-8")
            relative(name)
            if name in entries or not _valid_sha(oid):
                raise ConfigError("invalid Git tree inventory")
            entries[name] = (mode, kind, oid)
    except (ValueError, UnicodeError) as exc:
        raise ConfigError("invalid Git tree inventory") from exc
    return entries


def _checkout(root):
    try:
        top = Path(_git(root, "rev-parse", "--show-toplevel").decode().rstrip("\r\n"))
        if top.resolve() != root:
            raise ConfigError("change planning requires a Git checkout root")
        return _required_sha(_git(root, "rev-parse", "HEAD").decode().strip(), "checkout")
    except (OSError, UnicodeError, subprocess.CalledProcessError) as exc:
        raise ConfigError("cannot read exact Git checkout") from exc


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
        ["git", "--no-replace-objects", "-C", str(root), *args], stderr=subprocess.DEVNULL)
