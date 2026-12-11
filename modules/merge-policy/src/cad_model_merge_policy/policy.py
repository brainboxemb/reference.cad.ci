"""Classify allowed branch integrations."""

_PERMANENT_MERGES = frozenset({
    ("dev", "main"),
    ("main", "dev"),
    ("dev", "exp"),
    ("exp", "dev"),
})


_PERMANENT_BRANCHES = frozenset(branch for pair in _PERMANENT_MERGES for branch in pair)


class MergePolicyError(RuntimeError):
    """Branch integration violates project policy."""


def route_for_ci(evidence: dict, *, reference_local: bool = False,
                 branches: dict | None = None) -> dict:
    """Determine test-route eligibility from validated source evidence.

    This does not authorize merge, publication, or successful acceptance.
    """
    if type(reference_local) is not bool or not isinstance(evidence, dict):
        raise MergePolicyError("invalid CI route policy or evidence")
    repo_id = evidence.get("repository_id")
    source_id = evidence.get("source_repository_id")
    if (type(repo_id) is not int or repo_id < 1
            or type(source_id) is not int or source_id != repo_id):
        raise MergePolicyError("foreign or invalid CI source repository")
    event = evidence.get("event")
    source = evidence.get("source_branch")
    target = evidence.get("target_branch")
    if not isinstance(source, str) or not source:
        raise MergePolicyError("missing CI source branch")
    prefixes = None if reference_local else _configured_prefixes(branches)
    policy = "reference-local" if reference_local else "integrated"
    if event == "pull_request":
        if not isinstance(target, str) or not target or type(evidence.get("draft")) is not bool:
            raise MergePolicyError("invalid CI pull request route")
        if reference_local:
            if target != "main" or not source.startswith("issue/"):
                raise MergePolicyError(f"unsupported reference-local CI route: {source} -> {target}")
            kind = "temporary"
        else:
            merge_method(head=source, base=target)
            if is_permanent_merge(head=source, base=target):
                kind = "permanent"
            else:
                if prefixes is not None and not source.startswith(prefixes):
                    raise MergePolicyError(f"CI source prefix not configured: {source}")
                kind = ("governance" if is_main_governance(head=source, base=target)
                        else "release" if target == "main" else "temporary")
    elif event in ("push", "workflow_dispatch"):
        allowed = {"main"} if reference_local else _PERMANENT_BRANCHES
        if target is not None or source not in allowed:
            raise MergePolicyError(f"unsupported CI branch event: {source}")
        kind = "permanent"
    else:
        raise MergePolicyError("unsupported CI route event")
    return {"policy": policy, "kind": kind, "source": source, "target": target}


def merge_method(*, head: str, base: str) -> str:
    if is_permanent_merge(head=head, base=base):
        return "merge"
    if base in {"dev", "exp"} and head.startswith(
        ("issue/", "fix/", "feature/", "docs/", "chore/")
    ):
        return "squash"
    if is_main_governance(head=head, base=base):
        return "squash"
    if base == "main" and head.startswith("release/"):
        return "squash"
    raise MergePolicyError(f"unsupported branch integration: {head} -> {base}")


def is_main_governance(*, head: str, base: str) -> bool:
    """Return whether this is the narrow main-owned governance-docs lane."""

    return base == "main" and head.startswith("docs/")


def is_permanent_merge(*, head: str, base: str) -> bool:
    """Return whether this exact permanent direction requires a merge commit."""

    return (head, base) in _PERMANENT_MERGES


def _configured_prefixes(branches):
    if branches is None:
        return None
    if not isinstance(branches, dict) or any(
            branches.get(key) != expected for key, expected in
            (("stable", "main"), ("development", "dev"), ("experimental", "exp"))):
        raise MergePolicyError("unsupported integrated branch roles")
    prefixes = branches.get("temporary_prefixes")
    if (not isinstance(prefixes, list) or not prefixes or any(
            not isinstance(prefix, str) or not prefix or not prefix.endswith("/")
            for prefix in prefixes)):
        raise MergePolicyError("invalid integrated temporary prefixes")
    return tuple(prefixes)
