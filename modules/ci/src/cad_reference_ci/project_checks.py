"""Run project-local host unit checks; not a CAD build or release gate."""

import argparse
import json
from pathlib import Path
import subprocess
from time import perf_counter

from .roots import ConfigError, contained, load_roots, mapping, relative
from .runner import execute_python_tests


def _host_tests(repo, project):
    if project.profile is None:
        return None  # Existing single-root product tooling retains ownership.
    root = contained(repo, project.path)
    config = mapping(root / "ci.yml")
    build = mapping(root / "build.yml")
    if "test" not in build["tasks"] or "tests" not in config["roots"]:
        return None
    tests = contained(repo, project.path / relative(config["roots"]["tests"]))
    source = (contained(repo, project.path / relative(config["roots"]["source"]))
              if "source" in config["roots"] else root)
    if not tests.is_dir() or not source.is_dir() or not any(tests.rglob("test*.py")):
        raise ConfigError(f"configured host tests or source missing: {project.id}")
    return root, source, tests


def plan(repo: Path, changed=None) -> dict:
    roots = load_roots(repo)
    selected = roots.projects if changed is None else roots.affected(changed)
    checks, absent = [], []
    for project in selected:
        if _host_tests(repo, project) is None:
            absent.append(project.id)
        else:
            checks.append({"project": project.id})
    return {"include": checks, "without_host_tests": absent}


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
    execute = commands.add_parser("run")
    execute.add_argument("--scope", required=True, choices=["main", "test", "dev", "exp"])
    execute.add_argument("--project", required=True)
    args = parser.parse_args()
    if args.command == "plan":
        result = plan(args.repository, args.changed)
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
