"""Resolve immutable Jobs and execute one selected owner task.

A Job is a resolved test plan. GitHub schedules the matrix, not this module.
Task selection uses the existing project-root model and source unittest runner.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from time import perf_counter

from .roots import ConfigError, _ID, contained, load_roots, mapping, relative
from .runner import execute_python_tests

_SHA = re.compile(r"[0-9a-f]{40}")
_PATTERN = re.compile(r"test_[a-zA-Z0-9_]+\.py")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def source_sha(repo):
    value = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                    text=True).strip()
    if not _SHA.fullmatch(value):
        raise ConfigError("expected exact source revision")
    return value


def clean(repo, project):
    value = subprocess.check_output(
        ["git", "-C", str(repo), "status", "--porcelain=v1", "--untracked-files=all",
         "--", str(project.path), "ci.yml"], text=True)
    if value:
        raise ConfigError("project or repository configuration is not clean")


def resolve(repo, project_id, job_id, requested):
    """Resolve explicit task IDs to owner-local Python test selections.

    requested is a sequence of {"id", "task", "selected"} objects, provided by
    the caller. The task registry is project-owned; no commands in Job data.
    """
    repo = repo.resolve()
    roots = load_roots(repo)
    project = next((p for p in roots.projects if p.id == project_id), None)
    if project is None or project.profile is None:
        raise ConfigError("Job requires a configured project root")
    if not isinstance(job_id, str) or not _ID.fullmatch(job_id) or len(job_id) > 80:
        raise ConfigError("invalid Job ID")
    if not isinstance(requested, list) or not 1 <= len(requested) <= 16:
        raise ConfigError("Job requires 1–16 tasks")
    clean(repo, project)
    root = contained(repo, project.path)
    config = mapping(root / "ci.yml")
    build = mapping(root / "build.yml")
    if not {"test", "job"}.intersection(build["tasks"]):
        raise ConfigError("test or explicit job task is not enabled for project")
    registry_path = contained(repo, project.path / "tasks.yml")
    registry = mapping(registry_path)
    if set(registry) != {"schema", "tasks"} or not isinstance(registry["tasks"], dict):
        raise ConfigError("invalid owner task registry")
    source = contained(repo, project.path / relative(config["roots"]["source"]))
    tests = contained(repo, project.path / relative(config["roots"]["tests"]))
    if not source.is_dir() or not tests.is_dir():
        raise ConfigError("owner source or test root missing")
    tasks, ids = [], set()
    for entry in requested:
        if not isinstance(entry, dict) or set(entry) != {"id", "task", "selected"}:
            raise ConfigError("invalid requested task")
        ident, task, selected = entry["id"], entry["task"], entry["selected"]
        if (not isinstance(ident, str) or not _ID.fullmatch(ident) or len(ident) > 80
                or ident in ids or not isinstance(task, str)
                or not _ID.fullmatch(task) or type(selected) is not bool):
            raise ConfigError("invalid or duplicate task ID")
        ids.add(ident)
        definition = registry["tasks"].get(task)
        if (not isinstance(definition, dict) or set(definition) != {"test"}
                or not isinstance(definition["test"], str)
                or not _PATTERN.fullmatch(definition["test"])):
            raise ConfigError(f"unknown or unsupported owner task: {task}")
        test_file = contained(repo, project.path / relative(config["roots"]["tests"]) / definition["test"])
        if not test_file.is_file():
            raise ConfigError(f"owner test missing: {task}")
        tasks.append({"id": ident, "task": task, "selected": selected,
                      "reason": "REQUESTED" if selected else "NOT_REQUESTED",
                      "test": definition["test"]})
    data = {"schema": 1, "kind": "job-plan", "id": job_id, "project": project_id,
            "source_sha": source_sha(repo),
            "owner": {"root": project.path.as_posix(),
                      "source": source.relative_to(repo).as_posix(),
                      "tests": tests.relative_to(repo).as_posix()},
            "configuration": {p.relative_to(repo).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in (repo / "ci.yml", root / "ci.yml", root / "build.yml", registry_path)},
            "execution": {"scheduler": "github-matrix", "fail_fast": False}, "tasks": tasks}
    return {**data, "plan_sha256": digest(data)}


def verify(repo, job):
    if not isinstance(job, dict) or job.get("kind") != "job-plan":
        raise ConfigError("invalid Job plan")
    try:
        actual = resolve(repo, job["project"], job["id"],
                         [{k: row[k] for k in ("id", "task", "selected")} for row in job["tasks"]])
    except (KeyError, TypeError) as exc:
        raise ConfigError("invalid Job plan fields") from exc
    if actual != job:
        raise ConfigError("Job plan does not match exact source or configuration")
    return actual


def matrix(job):
    # Include explicitly skipped tasks so GitHub records their skipped step.
    return {"include": [{"task_id": row["id"], "selected": row["selected"]}
                        for row in job["tasks"]]}


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def execute_task(repo, job, task_id, output):
    repo = repo.resolve()
    verify(repo, job)
    task = next((t for t in job["tasks"] if t["id"] == task_id), None)
    if task is None:
        raise ConfigError("task not present in Job")
    if output.exists():
        raise ConfigError("task receipt already exists")
    start = perf_counter()
    status, code = "failure", 1
    try:
        if not task["selected"]:
            status, code = "skipped", 0
        else:
            owner = job["owner"]
            try:
                execute_python_tests(contained(repo, relative(owner["source"])),
                                     contained(repo, relative(owner["tests"])),
                                     cwd=contained(repo, relative(owner["root"])), pattern=task["test"])
            except subprocess.CalledProcessError as exc:
                code = exc.returncode if exc.returncode > 0 else 1
            else:
                verify(repo, job)
                status, code = "success", 0
    finally:
        write_new(output, {"schema": 1, "kind": "task-result", "source_sha": job["source_sha"],
                           "job_id": job["id"], "project": job["project"],
                           "plan_sha256": job["plan_sha256"], "task_id": task_id,
                           "status": status, "exit_code": code,
                           "elapsed_seconds": perf_counter() - start})
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=Path("."))
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("--project", required=True)
    plan.add_argument("--id", required=True)
    plan.add_argument("--request", type=Path, required=True)
    plan.add_argument("--output", type=Path, required=True)
    plan.add_argument("--github-output", type=Path)
    run = sub.add_parser("run")
    run.add_argument("--job", type=Path, required=True)
    run.add_argument("--task", required=True)
    run.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "plan":
        job = resolve(args.repository, args.project, args.id,
                      json.loads(args.request.read_text(encoding="utf-8")))
        write_new(args.output, job)
        if args.github_output:
            with args.github_output.open("a", encoding="utf-8") as stream:
                stream.write("matrix=" + json.dumps(matrix(job), separators=(",", ":")) + "\n")
        return 0
    return execute_task(args.repository, json.loads(args.job.read_text(encoding="utf-8")),
                        args.task, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
