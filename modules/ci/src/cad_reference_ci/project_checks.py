"""Run project-local host unit checks; not a CAD build or release gate."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from .roots import ConfigError, _SCOPE, contained, load_roots, mapping, relative
from . import changes, runner


def resolve_required_plan(repo: Path, *, branch: str, scope: str, changed=None,
                          roots=None) -> dict:
    """Resolve ordinary host checks without allowing a request to weaken scope."""
    repo = repo.resolve()
    if scope not in ("full", "affected"):
        raise ConfigError("unknown required host-check scope")
    branch = changes.validate_branch(repo, branch)
    if changed is not None and not isinstance(changed, (list, tuple)):
        raise ConfigError("expected changed path inventory")
    paths = None if changed is None else list(changed)
    if roots is None:
        roots = load_roots(repo)
    affected, reasons = roots.selection(paths)
    affected_ids = {project.id for project in affected}
    selected, decisions = [], []
    for project in roots.projects:
        root = contained(repo, project.path)
        config = mapping(root / "ci.yml")
        build = mapping(root / "build.yml")
        execution = config.get("execution")
        if (project.profile is None or not isinstance(execution, dict)
                or type(execution.get("host_tests")) is not bool):
            raise ConfigError(f"explicit host_tests declaration required: {project.id}")
        enabled = execution["host_tests"]
        if enabled:
            _host_owner(repo, project, config)
        request_branch = build.get("branch")
        if "branch" in build:
            request_branch = changes.validate_branch(repo, request_branch)
        request_status = ("UNBOUND_REQUEST" if request_branch is None else
                          "MATCHED_REQUEST" if request_branch == branch else
                          "STALE_REQUEST")
        tasks = build["tasks"]
        if len(set(tasks)) != len(tasks):
            raise ConfigError(f"duplicate requested tasks: {project.id}")
        impacted = project.id in affected_ids
        required = enabled and (scope == "full" or impacted)
        requested = enabled and request_status == "MATCHED_REQUEST" and "test" in tasks
        effective = required or requested
        reason = ("HOST_TESTS_DISABLED" if not enabled else
                  "REQUIRED_FULL_SCOPE" if required and scope == "full" else
                  "REQUIRED_AFFECTED_SCOPE" if required else
                  "ADDITIONAL_MATCHED_REQUEST" if requested else "NOT_REQUIRED_OR_REQUESTED")
        if effective:
            selected.append({"project": project.id})
        decisions.append({
            "project": project.id, "host_tests": enabled, "affected": impacted,
            "impact_reason": reasons[project.id], "request_branch": request_branch,
            "requested_tasks": tasks, "request_status": request_status,
            "required": required, "requested_host_test": requested,
            "selected": effective, "reason": reason,
        })
    return {"scope": scope, "branch": branch, "changed_paths": paths,
            "include": selected, "decisions": decisions}


def required_owners(repo, roots, project_ids):
    """Resolve the already selected host owners without reading work requests."""
    projects = {project.id: project for project in roots.projects}
    owners = {}
    for ident in project_ids:
        project = projects.get(ident)
        if project is None or ident in owners:
            raise ConfigError(f"invalid selected host owner: {ident}")
        config = mapping(contained(repo, project.path) / "ci.yml")
        if config.get("execution", {}).get("host_tests") is not True:
            raise ConfigError(f"host tests are not enabled: {ident}")
        owners[ident] = _host_owner(repo, project, config)
    return owners


def run_selected(repo: Path, scope: str, evidence_path: Path, changed=None):
    """Run the selected host tests on one checkout and retain the plan."""
    repo = repo.resolve()
    if scope not in _SCOPE:
        raise ConfigError("unknown output scope")
    sha = _source_sha(repo)
    roots = load_roots(repo)
    plan, evidence, owners = _resolve_plan(repo, roots, changed)
    _require_source(repo, sha)
    for project, _ in owners:
        _require_clean_product(repo, project)
    write_plan(evidence_path, evidence, sha)
    failed = []
    for project, owner in owners:
        _, error = _run_host(repo, roots, scope, project, owner, sha)
        if error is not None:
            print(f"Project {project.id} failed: {error}", file=sys.stderr, flush=True)
            failed.append(project.id)
    return {"selected": [row["project"] for row in plan["include"]], "failed": failed}


def run(repo: Path, scope: str, project_id: str) -> Path:
    """Run one project; retain the existing failure-raising interface."""
    repo = repo.resolve()
    roots = load_roots(repo)
    project = next((p for p in roots.projects if p.id == project_id), None)
    if project is None:
        raise ConfigError(f"unknown project: {project_id}")
    owner = _host_tests(repo, project)
    if owner is None:
        raise ConfigError(f"no configured host tests: {project_id}")
    output, error = _run_host(repo, roots, scope, project, owner, _source_sha(repo))
    if error is not None:
        raise error
    return output


def resolve_plan(repo: Path, changed=None):
    """Return the host-test plan and its selection evidence."""
    result, evidence, _ = _resolve_plan(repo, load_roots(repo), changed)
    return result, evidence


def plan(repo: Path, changed=None) -> dict:
    return resolve_plan(repo, changed)[0]


def write_plan(path, evidence, sha):
    """Retain the existing host-plan schema for both entrypoints."""
    record = dict(evidence, source_sha=sha, source_identity_basis="producer-checkout")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2, sort_keys=True)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", type=Path, default=Path("."))
    commands = parser.add_subparsers(dest="command", required=True)
    discover = commands.add_parser("plan")
    discover.add_argument("--changed", nargs="*", default=None)
    discover.add_argument("--github-output", type=Path)
    discover.add_argument("--evidence", type=Path)
    execute = commands.add_parser("run")
    execute.add_argument("--scope", required=True, choices=["main", "test", "dev", "exp"])
    execute.add_argument("--project", required=True)
    args = parser.parse_args()
    if args.command == "plan":
        result, evidence = resolve_plan(args.repository, args.changed)
        if args.evidence:
            write_plan(args.evidence, evidence, _source_sha(args.repository))
        print(json.dumps(result, indent=2))
        if args.github_output:
            matrix = {"include": result["include"]}
            with args.github_output.open("a", encoding="utf-8") as stream:
                stream.write("matrix=" + json.dumps(matrix, separators=(",", ":")) + "\n")
                stream.write("count=" + str(len(matrix["include"])) + "\n")
    else:
        print(run(args.repository, args.scope, args.project))


def _resolve_plan(repo, roots, changed):
    started = perf_counter()
    changed = None if changed is None else tuple(changed)
    selected, reasons = roots.selection(changed)
    chosen = {p.id for p in selected}
    checks, absent, decisions, effective, owners = [], [], [], [], []
    for project in roots.projects:
        root_selected = project.id in chosen
        decisions.append({"subject": f"project:{project.id}", "selected": root_selected,
                          "reason": reasons[project.id]})
        if not root_selected:
            continue
        owner, reason, config = _host_check(repo, project)
        if config is not None:
            effective.append({"project": project.id, **config})
        decisions.append({"subject": f"project:{project.id}:host-tests",
                          "selected": owner is not None, "reason": reason})
        if owner is None:
            absent.append(project.id)
        else:
            checks.append({"project": project.id})
            owners.append((project, owner))
    result = {"include": checks, "without_host_tests": absent}
    evidence = {
        "schema": 1, "kind": "host-check-plan", "owner": "ci",
        "scope": "host-checks-only",
        "changed_paths": None if changed is None else list(changed),
        "effective_configuration": {
            "modules_root": str(roots.modules), "build_root": str(roots.output),
            "projects": [{"id": p.id, "path": str(p.path), "profile": p.profile}
                         for p in roots.projects], "evaluated_host_checks": effective,
        },
        "decisions": decisions,
        "plan": result,
        "plan_sha256": hashlib.sha256(json.dumps(result, sort_keys=True,
            separators=(",", ":")).encode()).hexdigest(),
        "elapsed_seconds": perf_counter() - started,
    }
    return result, evidence, owners


def _host_check(repo, project):
    if project.profile is None:
        return None, "LEGACY_OWNER", None
    root = contained(repo, project.path)
    config = mapping(root / "ci.yml")
    build = mapping(root / "build.yml")
    # Only the settings consumed by this host-check planner are recorded.
    effective = {"profile": project.profile, "test_requested": "test" in build["tasks"],
                 "source": config["roots"].get("source"), "tests": config["roots"].get("tests")}
    if not effective["test_requested"]:
        return None, "HOST_TEST_TASK_NOT_SELECTED", effective
    if "tests" not in config["roots"]:
        return None, "HOST_TESTS_NOT_CONFIGURED", effective
    return _host_owner(repo, project, config), "HOST_TESTS_SELECTED", effective


def _host_owner(repo, project, config):
    """Validate and resolve the ordinary Python host-test source and tests."""
    root = contained(repo, project.path)
    if "tests" not in config["roots"]:
        raise ConfigError(f"configured host tests or source missing: {project.id}")
    tests = contained(repo, project.path / relative(config["roots"]["tests"]))
    source = (contained(repo, project.path / relative(config["roots"]["source"]))
              if "source" in config["roots"] else root)
    if not tests.is_dir() or not source.is_dir() or not any(tests.rglob("test*.py")):
        raise ConfigError(f"configured host tests or source missing: {project.id}")
    return root, source, tests


def _host_tests(repo, project):
    return _host_check(repo, project)[0]


def _require_clean_product(repo: Path, project) -> None:
    dirty = subprocess.check_output(
        ["git", "-C", str(repo), "status", "--porcelain=v1", "--untracked-files=all",
         "--", str(project.path)], text=True,
    )
    if dirty:
        raise ConfigError(f"product root has uncommitted changes: {project.id}")


def _source_sha(repo):
    return subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()


def _require_source(repo, sha):
    if _source_sha(repo) != sha:
        raise ConfigError("source revision changed during host checks")
    dirty = subprocess.check_output(
        ["git", "-C", str(repo), "status", "--porcelain=v1", "--", "ci.yml"], text=True)
    if dirty:
        raise ConfigError("repository configuration has uncommitted changes")


def _run_host(repo, roots, scope, project, owner, sha):
    """Handle only process failures; configuration and evidence errors propagate."""
    root, source, tests = owner
    _require_source(repo, sha)
    _require_clean_product(repo, project)
    output = contained(repo, roots.output_path(scope, project.id) / "host-tests.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    started = perf_counter()
    status, error = "failed", None
    try:
        try:
            runner.execute_python_tests(source, tests, cwd=root)
        except (subprocess.CalledProcessError, OSError) as exc:
            error = exc
        _require_clean_product(repo, project)
        _require_source(repo, sha)
        if error is None:
            status = "passed"
    finally:
        output.write_text(json.dumps({
            "schema": 1, "source_sha": sha, "scope": scope, "project": project.id,
            "profile": project.profile, "check": "host-tests", "status": status,
            "elapsed_seconds": perf_counter() - started,
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output, error


if __name__ == "__main__":
    main()
