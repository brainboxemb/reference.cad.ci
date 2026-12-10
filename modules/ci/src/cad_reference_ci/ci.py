"""Top-level entrypoint for an explicit consumer CI Job."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from . import jobs, module_checks
from .roots import ConfigError


def run_job(root, project, job_id, request, output):
    """Resolve and execute an explicit CI action using the owning modules.

    The caller supplies the requested action, scheduler and task selection.
    The runner does not know about Scenarios, mock responses or expected results.
    """
    if not isinstance(request, dict) or set(request) != {"action", "scheduler", "tasks"}:
        raise ConfigError("expected action, scheduler and tasks")
    if request["action"] != "test":
        raise ConfigError("unsupported CI action")
    if request["scheduler"] not in ("local", "local-parallel"):
        raise ConfigError("unsupported local scheduler")
    root, output = Path(root).resolve(), Path(output).resolve()
    if output.exists():
        raise ConfigError("CI output already exists")
    start = perf_counter()
    plan = jobs.resolve(root, project, job_id, request["tasks"],
                        scheduler=request["scheduler"])
    jobs.write_new(output / "job.json", plan)
    plan_seconds = perf_counter() - start
    result = jobs.execute_job(root, plan, output / "results")
    return {"plan": plan, "plan_seconds": plan_seconds, **result}


def run_modules(root):
    """Run all configured shared-module Unit Tests on one runner."""
    module_checks.run(Path(root).resolve())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--modules", action="store_true", help="Run all configured shared-module tests")
    parser.add_argument("--project")
    parser.add_argument("--id")
    parser.add_argument("--request", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    fields = (args.project, args.id, args.request, args.output)
    if args.modules:
        if any(value is not None for value in fields):
            parser.error("--modules cannot be combined with Job options")
        run_modules(args.root)
        return 0
    if any(value is None for value in fields):
        parser.error("Job execution requires --project, --id, --request and --output")
    request = json.loads(args.request.read_text(encoding="utf-8"))
    result = run_job(args.root, args.project, args.id, request, args.output)
    return int(result["conclusion"] != "success")


if __name__ == "__main__":
    raise SystemExit(main())
