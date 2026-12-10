"""Run project-local host unit checks; not a CAD build or release gate."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from time import perf_counter

from .roots import ConfigError, contained, load_roots, mapping, relative
from .runner import execute_python_tests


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
    tests = contained(repo, project.path / relative(config["roots"]["tests"]))
    source = (contained(repo, project.path / relative(config["roots"]["source"]))
              if "source" in config["roots"] else root)
    if not tests.is_dir() or not source.is_dir() or not any(tests.rglob("test*.py")):
        raise ConfigError(f"configured host tests or source missing: {project.id}")
    return (root, source, tests), "HOST_TESTS_SELECTED", effective


def _host_tests(repo, project):
    return _host_check(repo, project)[0]


def resolve_plan(repo: Path, changed=None):
    """Emit the matrix and its actual decisions from the same execution path."""
    started = perf_counter()
    changed = None if changed is None else tuple(changed)
    roots = load_roots(repo)
    selected, reasons = roots.selection(changed)
    chosen = {p.id for p in selected}
    checks, absent, decisions, effective = [], [], [], []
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
    return result, evidence


def plan(repo: Path, changed=None) -> dict:
    return resolve_plan(repo, changed)[0]


def _require_clean_product(repo: Path, project) -> None:
    dirty = subprocess.check_output(
        ["git", "-C", str(repo), "status", "--porcelain=v1", "--untracked-files=all",
         "--", str(project.path)], text=True,
    )
    if dirty:
        raise ConfigError(f"product root has uncommitted changes: {project.id}")


def run(repo: Path, scope: str, project_id: str) -> Path:
    repo = repo.resolve()
    roots = load_roots(repo)
    projects = {p.id: p for p in roots.projects}
    if project_id not in projects:
        raise ConfigError(f"unknown project: {project_id}")
    project = projects[project_id]
    owner = _host_tests(repo, project)
    if owner is None:
        raise ConfigError(f"no configured host tests: {project_id}")
    root, source, tests = owner
    _require_clean_product(repo, project)
    output = contained(repo, roots.output_path(scope, project_id) / "host-tests.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    # This is local candidate evidence only. Never publish from this entrypoint.
    sha = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    started = perf_counter()
    status = "failed"
    try:
        execute_python_tests(source, tests, cwd=root)
        _require_clean_product(repo, project)
        current = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
        if current != sha:
            raise ConfigError("source revision changed during host checks")
        status = "passed"
    finally:
        output.write_text(json.dumps({
            "schema": 1, "source_sha": sha, "scope": scope, "project": project_id,
            "profile": project.profile, "check": "host-tests", "status": status,
            "elapsed_seconds": perf_counter() - started,
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output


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
            evidence["source_sha"] = subprocess.check_output(
                ["git", "-C", str(args.repository), "rev-parse", "HEAD"], text=True).strip()
            evidence["source_identity_basis"] = "producer-checkout"
            args.evidence.parent.mkdir(parents=True, exist_ok=True)
            with args.evidence.open("x", encoding="utf-8") as stream:
                json.dump(evidence, stream, indent=2, sort_keys=True)
                stream.write("\n")
        print(json.dumps(result, indent=2))
        if args.github_output:
            matrix = {"include": result["include"]}
            with args.github_output.open("a", encoding="utf-8") as stream:
                stream.write("matrix=" + json.dumps(matrix, separators=(",", ":")) + "\n")
                stream.write("count=" + str(len(matrix["include"])) + "\n")
    else:
        print(run(args.repository, args.scope, args.project))


if __name__ == "__main__":
    main()
