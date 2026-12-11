"""Top-level entrypoint for consumer CI."""

import argparse
import json
import os
from pathlib import Path, PurePosixPath
from time import perf_counter

from . import changes, consumer_checks, jobs, module_checks, policy_checks, project_checks
from .items import classify_paths, discover_modules
from .roots import ConfigError, contained, load_roots, mapping


_MAX_PLAN_BYTES = 16 * 1024 * 1024


def plan_consumer(root, event_name, event, *, event_sha, repository_id, source_ref):
    """Compose the initial integrated fixture plan without executing it."""
    root = Path(root).resolve()
    evidence = plan_changes(root, event_name, event, event_sha=event_sha,
                            repository_id=repository_id, source_ref=source_ref)
    return _consumer_plan(root, {**evidence, "event_ref": source_ref})


def verify_consumer_plan(root, plan, event_name, event, *, event_sha,
                         repository_id, source_ref):
    """Verify a retained plan against independently supplied event inputs."""
    if (not isinstance(plan, dict) or type(plan.get("schema")) is not int
            or plan["schema"] != 1 or plan.get("kind") != "consumer-plan"):
        raise ConfigError("invalid consumer plan")
    data = dict(plan)
    digest = data.pop("plan_sha256", None)
    try:
        valid_digest = digest == jobs.digest(data)
    except (TypeError, ValueError) as exc:
        raise ConfigError("invalid consumer plan fields") from exc
    if not valid_digest:
        raise ConfigError("consumer plan digest mismatch")
    actual = plan_consumer(root, event_name, event, event_sha=event_sha,
                           repository_id=repository_id, source_ref=source_ref)
    if actual != plan:
        raise ConfigError("consumer plan differs from exact event, source or configuration")
    return actual


def run_consumer(root, plan, event_name, event, *, event_sha, repository_id,
                 source_ref, output, approved_policy_sha256=None):
    """Execute a retained plan only after independent policy verification."""
    root, output = Path(root).resolve(), Path(output).resolve()
    policy = verify_consumer_policy(
        root, plan, event_name, event, event_sha=event_sha,
        repository_id=repository_id, source_ref=source_ref,
        approved_policy_sha256=approved_policy_sha256)
    return consumer_checks.execute(root, plan, policy, output)


def verify_consumer_result(root, plan, event_name, event, *, event_sha,
                           repository_id, source_ref, output, approved_policy_sha256=None):
    """Verify completed evidence without executing or authorizing product work."""
    root = Path(root).resolve()
    policy = verify_consumer_policy(
        root, plan, event_name, event, event_sha=event_sha,
        repository_id=repository_id, source_ref=source_ref,
        approved_policy_sha256=approved_policy_sha256)
    return consumer_checks.verify_result(root, plan, policy, Path(output))


def verify_consumer_policy(root, plan, event_name, event, *, event_sha,
                           repository_id, source_ref, approved_policy_sha256=None):
    """Verify the applicable policy basis for isolated consumer execution."""
    if event_name in ("push", "workflow_dispatch"):
        if approved_policy_sha256 is not None:
            raise ConfigError("PR policy approval is not valid for a permanent event")
        root = Path(root).resolve()
        actual = verify_consumer_plan(
            root, plan, event_name, event, event_sha=event_sha,
            repository_id=repository_id, source_ref=source_ref)
        receipt = policy_checks.permanent_receipt(root, actual)
        changes.require_configuration(root, actual["configuration"])
        changes.require_clean_checkout(root, actual["source"]["checkout_sha"])
        return receipt
    report = review_consumer_policy(
        root, plan, event_name, event, event_sha=event_sha,
        repository_id=repository_id, source_ref=source_ref)
    return policy_checks.pr_receipt(
        report, draft=plan["source"]["draft"], scope=plan["scope"],
        approved_policy_sha256=approved_policy_sha256)


def review_consumer_policy(root, plan, event_name, event, *, event_sha,
                           repository_id, source_ref):
    """Describe exact proposed durable PR policy changes without approving them."""
    if event_name != "pull_request":
        raise ConfigError("isolated policy verification requires a pull request")
    root = Path(root).resolve()
    actual = verify_consumer_plan(
        root, plan, event_name, event, event_sha=event_sha,
        repository_id=repository_id, source_ref=source_ref)
    report = policy_checks.review(root, actual)
    changes.require_configuration(root, actual["configuration"])
    changes.require_clean_checkout(root, actual["source"]["checkout_sha"])
    return report


def plan_changes(root, event_name, event, *, event_sha, repository_id, source_ref,
                 draft_feedback=False, change_entries=False,
                 regular_first_parent=False, require_pr_merge=False):
    """Read exact event and changed-path evidence without executing product work."""
    return changes.resolve(Path(root), event_name, event, event_sha=event_sha,
                           repository_id=repository_id, source_ref=source_ref,
                           draft_feedback=draft_feedback, change_entries=change_entries,
                           regular_first_parent=regular_first_parent,
                           require_pr_merge=require_pr_merge)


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
    actions.add_argument("--review-consumer-policy", action="store_true",
                         help="Inspect proposed durable PR policy changes without approval")
    actions.add_argument("--verify-consumer-result", action="store_true",
                         help="Verify completed isolated consumer evidence")
    actions.add_argument("--run-consumer", action="store_true",
                         help="Execute a retained isolated consumer plan")
    actions.add_argument("--consumer", action="store_true",
                         help="Plan and execute the isolated consumer from hosted inputs")
    parser.add_argument("--draft-feedback", action="store_true",
                        help="Also compare the previous head of a draft PR")
    parser.add_argument("--change-entries", action="store_true",
                        help="Include Git change status and file modes")
    parser.add_argument("--regular-first-parent", action="store_true",
                        help="Report strict first-parent regular change eligibility")
    parser.add_argument("--require-pr-merge", action="store_true",
                        help="Require the exact event merge checkout for PR comparisons")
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
    if args.change_entries and not args.plan_changes:
        parser.error("--change-entries requires --plan-changes")
    if args.regular_first_parent and not (args.plan_changes and args.change_entries):
        parser.error("--regular-first-parent requires --plan-changes and --change-entries")
    if args.require_pr_merge and not args.plan_changes:
        parser.error("--require-pr-merge requires --plan-changes")
    if args.plan_changes or args.plan_consumer:
        forbidden = (args.project, args.id, args.request, *project_fields)
        if (any(value is not None for value in forbidden)
                or (args.plan_changes and args.output is not None)):
            parser.error("read-only planning cannot be combined with execution options")
        try:
            if args.plan_consumer:
                result = plan_consumer(args.root, **changes.hosted_inputs(os.environ))
                if args.output is not None:
                    _retain_consumer_plan(args.root, args.output, result)
                    return 0
            else:
                result = changes.resolve_hosted(args.root, os.environ,
                                                draft_feedback=args.draft_feedback,
                                                change_entries=args.change_entries,
                                                regular_first_parent=args.regular_first_parent,
                                                require_pr_merge=args.require_pr_merge)
        except ConfigError as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return 0
    if args.review_consumer_policy:
        if (args.project is not None or args.id is not None or args.output is not None
                or args.request is None or any(value is not None for value in project_fields)):
            parser.error("--review-consumer-policy requires --request only")
        try:
            result = review_consumer_policy(args.root, _read_consumer_plan(args.request),
                                            **changes.hosted_inputs(os.environ))
        except ConfigError as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return 0
    if args.verify_consumer_result:
        if (args.project is not None or args.id is not None or args.output is not None
                or args.scope is not None or args.changed is not None
                or args.request is None or args.evidence is None):
            parser.error("--verify-consumer-result requires --request and --evidence only")
        try:
            result = verify_consumer_result(
                args.root, _read_consumer_plan(args.request),
                **changes.hosted_inputs(os.environ), output=args.evidence)
        except ConfigError as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return 0
    if args.consumer:
        if (args.project is not None or args.id is not None
                or args.request is not None or args.output is None
                or any(value is not None for value in project_fields)):
            parser.error("--consumer requires --output only")
        try:
            context = changes.hosted_inputs(os.environ)
            plan = plan_consumer(args.root, **context)
            result = run_consumer(args.root, plan, **context, output=args.output)
        except ConfigError as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return int(result["conclusion"] != "success")
    if args.run_consumer:
        if (args.project is not None or args.id is not None
                or args.request is None or args.output is None
                or any(value is not None for value in project_fields)):
            parser.error("--run-consumer requires --request and --output only")
        try:
            result = run_consumer(args.root, _read_consumer_plan(args.request),
                                  **changes.hosted_inputs(os.environ), output=args.output)
        except ConfigError as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return int(result["conclusion"] != "success")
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


def _retain_consumer_plan(root, path, plan):
    if path.is_symlink():
        raise ConfigError("consumer plan output must not be a symlink")
    output = path.resolve()
    if output.exists() or output.is_relative_to(root.resolve()):
        raise ConfigError("consumer plan output must be new and outside the checkout")
    try:
        jobs.write_new(output, plan)
    except OSError as exc:
        raise ConfigError("cannot retain consumer plan") from exc


def _read_consumer_plan(path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(_MAX_PLAN_BYTES + 1)
        if len(raw) > _MAX_PLAN_BYTES:
            raise ConfigError("retained consumer plan exceeds size bound")
        return json.loads(raw)
    except ConfigError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise ConfigError("cannot read retained consumer plan") from exc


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
        root_identity = changes.configuration_identity(root, evidence["checkout_sha"],
                                                       ["ci.yml"])
        config = mapping(contained(root, PurePosixPath("ci.yml")))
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
    roots = load_roots(root)
    modules = discover_modules(root, roots)
    configuration = changes.configuration_identity(
        root, evidence["checkout_sha"],
        _configuration_paths(root, evidence["checkout_sha"], roots, modules))
    if configuration["ci.yml"] != root_identity["ci.yml"]:
        raise ConfigError("root configuration changed during planning")
    impact = (classify_paths(root, modules, roots.product_prefixes(config), paths)
              if scope == "affected" and paths is not None else None)
    product_owned = [row["path"] for row in impact or ()
                     if row["reason"] == "PRODUCT_OWNED"]
    host_paths = (paths if impact is None else
                  [row["path"] for row in impact if row["reason"] != "MODULE_TEST_ONLY"])
    result = {
        "schema": 1, "kind": "consumer-plan",
        "source": evidence, "route": route, "scope": scope, "scope_reason": reason,
        "impact": impact,
        "configuration": configuration,
        "modules": module_checks.resolve_plan(
            root, None if scope == "full" else paths, modules=modules,
            product_owned=product_owned),
        "host_checks": project_checks.resolve_required_plan(
            root, branch=evidence["source_branch"], scope=scope, changed=host_paths,
            roots=roots),
    }
    result["execution"] = consumer_checks.resolve_execution(
        root, roots, modules, result["modules"], result["host_checks"])
    changes.require_configuration(root, configuration)
    changes.require_clean_checkout(root, evidence["checkout_sha"])
    return {**result, "plan_sha256": jobs.digest(result)}


def _configuration_paths(root, sha, roots, modules):
    paths = {"ci.yml"}
    for project in roots.projects:
        paths.update((project.path / name).as_posix()
                     for name in ("ci.yml", "build.yml"))
    discovered = {(module.root.relative_to(root) / "ci.yml").as_posix()
                  for module in modules}
    committed = {
        name for name in changes.tracked_paths(root, sha, roots.modules.as_posix())
        if PurePosixPath(name).name == "ci.yml"
        and PurePosixPath(name).parent.parent == roots.modules
    }
    if discovered != committed:
        raise ConfigError("module configuration inventory differs from committed source")
    for module in modules:
        paths.update((module.root.relative_to(root) / name).as_posix()
                     for name in ("ci.yml", "pyproject.toml"))
    return sorted(paths)


if __name__ == "__main__":
    raise SystemExit(main())
