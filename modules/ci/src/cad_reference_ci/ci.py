"""Top-level entrypoint for consumer CI."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter

from . import changes, jobs, module_checks, project_checks
from .roots import ConfigError, contained, mapping


def plan_consumer(root, event_name, event, *, event_sha, repository_id, source_ref):
    """Compose the initial integrated fixture plan without executing it."""
    root = Path(root).resolve()
    evidence = plan_changes(root, event_name, event, event_sha=event_sha,
                            repository_id=repository_id, source_ref=source_ref)
    return _consumer_plan(root, evidence)


def plan_changes(root, event_name, event, *, event_sha, repository_id, source_ref,
                 draft_feedback=False):
    """Read exact event and changed-path evidence without executing product work."""
    return changes.resolve(Path(root), event_name, event, event_sha=event_sha,
                           repository_id=repository_id, source_ref=source_ref,
                           draft_feedback=draft_feedback)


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


def plan_host_checks(root, *, branch, scope, changed=None):
    """Resolve required and requested ordinary host checks without execution."""
    return project_checks.resolve_required_plan(Path(root), branch=branch,
                                               scope=scope, changed=changed)


def plan_modules(root, changed=None):
    """Resolve shared-module ownership without running tests."""
    return module_checks.resolve_plan(Path(root).resolve(), changed)


def run_modules(root):
    """Run all configured shared-module Unit Tests on one runner."""
    module_checks.run(Path(root).resolve())


def run_projects(root, scope, evidence, changed=None):
    """Run the selected project host tests through the existing planner."""
    return project_checks.run_selected(Path(root).resolve(), scope, Path(evidence), changed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--modules", action="store_true", help="Run all configured shared-module tests")
    actions.add_argument("--projects", action="store_true", help="Run selected project host tests")
    actions.add_argument("--plan-changes", action="store_true",
                         help="Read exact hosted change evidence without running tests")
    actions.add_argument("--plan-consumer", action="store_true",
                         help="Compose an integrated consumer plan without running tests")
    parser.add_argument("--draft-feedback", action="store_true",
                        help="Also compare the previous head of a draft PR")
    parser.add_argument("--scope", choices=["main", "test", "dev", "exp"])
    parser.add_argument("--changed", nargs="*", default=None)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--project")
    parser.add_argument("--id")
    parser.add_argument("--request", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    fields = (args.project, args.id, args.request, args.output)
    project_fields = (args.scope, args.changed, args.evidence)
    if args.draft_feedback and not args.plan_changes:
        parser.error("--draft-feedback requires --plan-changes")
    if args.plan_changes or args.plan_consumer:
        if any(value is not None for value in (*fields, *project_fields)):
            parser.error("read-only planning cannot be combined with execution options")
        try:
            result = changes.resolve_hosted(args.root, os.environ,
                                            draft_feedback=args.draft_feedback)
            if args.plan_consumer:
                result = _consumer_plan(args.root.resolve(), result)
        except ConfigError as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return 0
    if args.modules:
        if any(value is not None for value in (*fields, *project_fields)):
            parser.error("--modules cannot be combined with Job or project options")
        run_modules(args.root)
        return 0
    if args.projects:
        if any(value is not None for value in fields) or args.scope is None or args.evidence is None:
            parser.error("--projects requires --scope and --evidence, without Job options")
        result = run_projects(args.root, args.scope, args.evidence, args.changed)
        print(json.dumps(result, indent=2))
        return int(bool(result["failed"]))
    if any(value is not None for value in project_fields):
        parser.error("project options require --projects")
    if any(value is None for value in fields):
        parser.error("Job execution requires --project, --id, --request and --output")
    request = json.loads(args.request.read_text(encoding="utf-8"))
    result = run_job(args.root, args.project, args.id, request, args.output)
    return int(result["conclusion"] != "success")


def _consumer_plan(root, evidence):
    # The full snapshot owns integrated route policy separately from CI-only
    # installation and explicit Job actions.
    try:
        from cad_model_merge_policy.policy import MergePolicyError, route_for_ci
    except ImportError as exc:
        raise ConfigError("consumer planning requires the installed merge-policy module") from exc
    try:
        route = route_for_ci(evidence)
        changes.require_clean_checkout(root, evidence["checkout_sha"])
        config = mapping(contained(root, Path("ci.yml")))
        if "branches" in config:
            if not isinstance(config["branches"], dict):
                raise ConfigError("invalid integrated branches mapping")
            route = route_for_ci(evidence, branches=config["branches"])
    except MergePolicyError as exc:
        raise ConfigError(str(exc)) from exc

    if route["kind"] == "temporary" and evidence["draft"]:
        scope, reason = "affected", "DRAFT_TEMPORARY_AFFECTED"
    else:
        scope, reason = "full", "FIXTURE_FULL_SCOPE"
    paths = evidence["changed_paths"]
    result = {
        "source": evidence, "route": route, "scope": scope, "scope_reason": reason,
        "modules": plan_modules(root, None if scope == "full" else paths),
        "host_checks": plan_host_checks(root, branch=evidence["source_branch"],
                                        scope=scope, changed=paths),
    }
    changes.require_clean_checkout(root, evidence["checkout_sha"])
    return result


if __name__ == "__main__":
    raise SystemExit(main())
