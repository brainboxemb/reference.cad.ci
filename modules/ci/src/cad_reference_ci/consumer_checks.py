"""Execute an independently verified consumer selection on one isolated runner."""

import hashlib
import json
import math
import re
import subprocess
from time import perf_counter

from . import changes, dependencies, jobs, project_checks, runner
from .items import select
from .roots import ConfigError, contained, relative


_MAX_RECORD_BYTES = 16 * 1024 * 1024
_SETUP_TIMEOUT_SECONDS = 180
_CHECK_TIMEOUT_SECONDS = 120


def resolve_execution(root, roots, modules, module_plan, host_plan):
    """Describe the exact selected execution inputs without running anything."""
    selected = select(modules, [row["module"] for row in module_plan["include"]])
    projects = project_checks.required_owners(
        root, roots, [row["project"] for row in host_plan["include"]])
    requests, requirements = runner.resolve_dependencies(selected)
    checks = [
        _check(root, f"module:{module.id}", root,
               module.root / "src", module.root / "tests",
               requires=("module-setup",) if requests[module.id] else ())
        for module in selected
    ]
    checks.extend(_check(root, f"project:{ident}:host-tests", *owner)
                  for ident, owner in projects.items())
    by_subject = {row["subject"]: row for row in checks}
    ordered = _ordered_subjects(checks)
    return {"scheduler": "local", "fail_fast": False,
            "runtime": runner.runtime_identity(),
            "timeouts": {"setup_seconds": _SETUP_TIMEOUT_SECONDS,
                         "check_seconds": _CHECK_TIMEOUT_SECONDS},
            "dependencies": list(requirements),
            "checks": [by_subject[subject] for subject in ordered]}


def execute(root, plan, policy, output):
    """Run the verified selected owners, retaining results separately from the plan."""
    root, output = root.resolve(), output.resolve()
    if output.exists() or output.is_relative_to(root):
        raise ConfigError("consumer output must be new and outside the checkout")
    started = perf_counter()
    execution = plan["execution"]
    work = {}
    prerequisites = {}
    for row in execution["checks"]:
        subject = row["subject"]
        cwd = root if row["cwd"] == "." else contained(root, relative(row["cwd"]))
        source = contained(root, relative(row["source"]))
        tests = contained(root, relative(row["tests"]))
        if (subject in work or not cwd.is_dir() or not source.is_dir()
                or not tests.is_dir() or not any(
                    path.is_file() for path in tests.rglob("test*.py"))):
            raise ConfigError(f"configured source or tests missing or duplicated: {subject}")
        work[subject] = (cwd, source, tests)
        prerequisites[subject] = row["requires"]

    dependencies = tuple(execution["dependencies"])
    decisions = _decisions(plan)
    execution_decisions = _execution_decisions(decisions, execution["checks"])
    identity = _identity(plan, policy)
    _require_identity(root, plan)
    output.mkdir(parents=True, exist_ok=False)
    records = {}
    _write_record(output, records, "consumer-plan.json", plan)
    _write_record(output, records, "policy.json", policy)
    setup = _setup(dependencies, execution["timeouts"]["setup_seconds"])
    _require_identity(root, plan)
    _write_record(output, records, "setup.json", {
        "schema": 1, "kind": "consumer-setup-result", **identity,
        "runtime": runner.runtime_identity(),
        "dependencies": list(dependencies), **setup,
    })

    recorded = {}
    outcomes = {"module-setup": setup["status"]}
    for kind, ident, selected, reason in execution_decisions:
        subject = _subject(kind, ident)
        if not selected:
            outcome = _not_run("skipped", "NOT_SELECTED")
        elif blocked := _blocked_reason(prerequisites[subject], outcomes):
            outcome = _not_run("blocked", blocked)
        else:
            _require_identity(root, plan)
            cwd, source, tests = work[subject]
            outcome = _invoke(runner.execute_python_tests, source, tests, cwd=cwd,
                              timeout=execution["timeouts"]["check_seconds"])
            _require_identity(root, plan)
        outcomes[subject] = outcome["status"]
        receipt_path = _receipt_path(kind, ident)
        _write_record(output, records, receipt_path, {
            "schema": 1, "kind": "consumer-check-result", **identity,
            "subject": subject, "selected": selected, "selection_reason": reason,
            **outcome,
        })
        recorded[subject] = {"subject": subject, "status": outcome["status"],
                             "receipt": receipt_path}

    results = [recorded[_subject(kind, ident)] for kind, ident, _, _ in decisions]
    _require_identity(root, plan)
    _require_records(output, records)
    failed = setup["status"] == "failure" or any(
        result["status"] not in ("success", "skipped") for result in results)
    result = {
        "schema": 1, "kind": "consumer-result", **identity,
        "conclusion": "failure" if failed else "success",
        "selected_count": len(work), "checks": results,
        "setup_receipt": "setup.json", "runtime": runner.runtime_identity(),
        "evidence": _evidence(records),
        "elapsed_seconds": perf_counter() - started,
    }
    jobs.write_new(output / "consumer-result.json", result)
    return result


def verify_result(root, plan, policy, output):
    """Check completed producer records against an independently verified plan."""
    if output.is_symlink() or output.resolve().is_relative_to(root.resolve()):
        raise ConfigError("consumer evidence must be outside the checkout")
    output = output.resolve()
    result, summary = _read_record(output, "consumer-result.json")
    decisions = _decisions(plan)
    execution_decisions = _execution_decisions(decisions, plan["execution"]["checks"])
    names = {"consumer-plan.json", "policy.json", "setup.json"}
    names.update(_receipt_path(kind, ident) for kind, ident, _, _ in decisions)
    evidence = result.get("evidence")
    if not isinstance(evidence, dict) or set(evidence) != names:
        raise ConfigError("invalid consumer evidence inventory")
    records = {}
    for name, row in evidence.items():
        if (not isinstance(row, dict) or set(row) != {"bytes", "sha256"}
                or type(row["bytes"]) is not int or not 0 < row["bytes"] <= _MAX_RECORD_BYTES
                or not isinstance(row["sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])):
            raise ConfigError(f"invalid consumer evidence identity: {name}")
        records[name] = (row["bytes"], row["sha256"])
    _require_records(output, {**records, "consumer-result.json": summary})
    _require_record(_read_checked(output, records, "consumer-plan.json"), plan)
    _require_record(_read_checked(output, records, "policy.json"), policy)

    identity = _identity(plan, policy)
    execution = plan["execution"]
    setup = _read_checked(output, records, "setup.json")
    setup_outcome = _validated_outcome(
        setup, None if execution["dependencies"] else
        _not_run("skipped", "NO_MODULE_DEPENDENCIES"))
    _require_record(setup, {"schema": 1, "kind": "consumer-setup-result", **identity,
                            "runtime": execution["runtime"],
                            "dependencies": execution["dependencies"], **setup_outcome})
    required = {row["subject"]: row["requires"] for row in execution["checks"]}
    recorded = {}
    outcomes = {"module-setup": setup_outcome["status"]}
    elapsed = setup_outcome["elapsed_seconds"]
    for kind, ident, selected, reason in execution_decisions:
        subject = _subject(kind, ident)
        name = _receipt_path(kind, ident)
        row = _read_checked(output, records, name)
        expected = None
        if not selected:
            expected = _not_run("skipped", "NOT_SELECTED")
        elif blocked := _blocked_reason(required[subject], outcomes):
            expected = _not_run("blocked", blocked)
        outcome = _validated_outcome(row, expected)
        outcomes[subject] = outcome["status"]
        _require_record(row, {"schema": 1, "kind": "consumer-check-result", **identity,
                              "subject": subject, "selected": selected,
                              "selection_reason": reason, **outcome})
        recorded[subject] = {"subject": subject, "status": outcome["status"], "receipt": name}
        elapsed += outcome["elapsed_seconds"]
    checks = [recorded[_subject(kind, ident)] for kind, ident, _, _ in decisions]
    failed = setup_outcome["status"] == "failure" or any(
        row["status"] not in ("success", "skipped") for row in checks)
    duration = result.get("elapsed_seconds")
    if not _valid_duration(duration) or duration < elapsed:
        raise ConfigError("invalid consumer aggregate duration")
    _require_record(result, {
        "schema": 1, "kind": "consumer-result", **identity,
        "conclusion": "failure" if failed else "success",
        "selected_count": len(required), "checks": checks,
        "setup_receipt": "setup.json", "runtime": execution["runtime"], "evidence": evidence,
        "elapsed_seconds": duration,
    })
    return result


def _ordered_subjects(checks):
    graph = {"module-setup": ()}
    for row in checks:
        if row["subject"] in graph:
            raise ConfigError("duplicate execution subject")
        graph[row["subject"]] = row["requires"]
    ordered = dependencies.prerequisite_order(graph, tuple(graph))
    return [subject for subject in ordered if subject != "module-setup"]


def _execution_decisions(decisions, checks):
    by_subject = {_subject(kind, ident): (kind, ident, selected, reason)
                  for kind, ident, selected, reason in decisions}
    selected = {name for name, row in by_subject.items() if row[2]}
    subjects = [row["subject"] for row in checks]
    if (len(by_subject) != len(decisions) or set(subjects) != selected
            or subjects != _ordered_subjects(checks)):
        raise ConfigError("verified selection does not match executable owners or order")
    excluded = [row for row in decisions if not row[2]]
    return excluded + [by_subject[subject] for subject in subjects]


def _blocked_reason(required, outcomes):
    failed = [subject for subject in required if outcomes.get(subject) != "success"]
    if not failed:
        return None
    return "MODULE_SETUP_FAILED" if failed == ["module-setup"] else "PREREQUISITE_FAILED"


def _decisions(plan):
    return [
        ("module", row["subject"].removeprefix("module:"), row["selected"], row["reason"])
        for row in plan["modules"]["decisions"]
    ] + [
        ("project", row["project"], row["selected"], row["reason"])
        for row in plan["host_checks"]["decisions"]
    ]


def _identity(plan, policy):
    return {"source_sha": plan["source"]["checkout_sha"],
            "plan_sha256": plan["plan_sha256"],
            "policy_target_sha": policy["target_sha"]}


def _receipt_path(kind, ident):
    return f"checks/{kind}/{ident}/result.json"


def _evidence(records):
    return {name: {"bytes": size, "sha256": digest}
            for name, (size, digest) in sorted(records.items())}


def _read_record(output, name):
    path = contained(output, relative(name))
    try:
        if not path.is_file():
            raise ConfigError(f"missing consumer evidence file: {name}")
        with path.open("rb") as stream:
            raw = stream.read(_MAX_RECORD_BYTES + 1)
        if len(raw) > _MAX_RECORD_BYTES:
            raise ConfigError(f"consumer evidence exceeds size bound: {name}")
        value = json.loads(raw, object_pairs_hook=_unique_keys)
        if not isinstance(value, dict):
            raise ConfigError(f"invalid consumer evidence object: {name}")
    except ConfigError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise ConfigError(f"cannot read consumer evidence: {name}") from exc
    return value, (len(raw), hashlib.sha256(raw).hexdigest())


def _read_checked(output, records, name):
    value, identity = _read_record(output, name)
    if identity != records[name]:
        raise ConfigError(f"consumer evidence changed: {name}")
    return value


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfigError("duplicate consumer evidence field")
        result[key] = value
    return result


def _require_record(actual, expected):
    try:
        equal = jobs.digest(actual) == jobs.digest(expected)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ConfigError("invalid consumer evidence fields") from exc
    if not equal:
        raise ConfigError("inconsistent consumer evidence")


def _valid_duration(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def _validated_outcome(row, expected):
    outcome = {name: row.get(name) for name in
               ("status", "exit_code", "result_reason", "elapsed_seconds")}
    if not _valid_duration(outcome["elapsed_seconds"]):
        raise ConfigError("invalid consumer outcome duration")
    if expected is not None:
        _require_record(outcome, expected)
        return outcome
    status, code, reason = (outcome["status"], outcome["exit_code"], outcome["result_reason"])
    valid = ((status == "success" and type(code) is int and code == 0
              and reason == "PROCESS_PASSED")
             or (status == "failure" and type(code) is int and code != 0
                 and reason == "PROCESS_FAILED")
             or (status == "failure" and code is None
                 and reason in ("PROCESS_START_ERROR", "PROCESS_TIMEOUT")))
    if not valid:
        raise ConfigError("invalid consumer process outcome")
    return outcome


def _check(root, subject, cwd, source, tests, *, requires=()):
    return {"subject": subject, "cwd": cwd.relative_to(root).as_posix(),
            "source": source.relative_to(root).as_posix(),
            "tests": tests.relative_to(root).as_posix(), "requires": list(requires)}


def _subject(kind, ident):
    return f"module:{ident}" if kind == "module" else f"project:{ident}:host-tests"


def _write_record(output, records, name, data):
    if output.resolve() != output or not output.is_dir():
        raise ConfigError("consumer evidence directory changed")
    path = contained(output, relative(name))
    jobs.write_new(path, data)
    content = path.read_bytes()
    records[name] = (len(content), hashlib.sha256(content).hexdigest())


def _require_records(output, records):
    """Check that the previously written evidence is complete and unchanged."""
    if output.resolve() != output or not output.is_dir():
        raise ConfigError("consumer evidence directory changed")
    try:
        actual = set()
        for path in output.rglob("*"):
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ConfigError("invalid consumer evidence file")
            if path.is_file():
                actual.add(path.relative_to(output).as_posix())
        if actual != set(records):
            raise ConfigError("consumer evidence inventory changed")
        for name, (size, digest) in records.items():
            path = contained(output, relative(name))
            if path.stat().st_size != size:
                raise ConfigError(f"consumer evidence changed: {name}")
            with path.open("rb") as stream:
                content = stream.read(size + 1)
            if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
                raise ConfigError(f"consumer evidence changed: {name}")
    except OSError as exc:
        raise ConfigError("cannot verify consumer evidence") from exc


def _require_identity(root, plan):
    changes.require_execution_checkout(root, plan["source"]["checkout_sha"])
    changes.require_configuration(root, plan["configuration"])
    if runner.runtime_identity() != plan["execution"]["runtime"]:
        raise ConfigError("consumer runtime changed during execution")


def _setup(dependencies, timeout):
    if not dependencies:
        return _not_run("skipped", "NO_MODULE_DEPENDENCIES")
    return _invoke(runner.install_dependencies, dependencies, timeout=timeout)


def _invoke(operation, *args, **kwargs):
    started = perf_counter()
    try:
        operation(*args, **kwargs)
    except subprocess.TimeoutExpired:
        status, code, reason = "failure", None, "PROCESS_TIMEOUT"
    except subprocess.CalledProcessError as exc:
        status, code, reason = "failure", exc.returncode, "PROCESS_FAILED"
    except OSError:
        status, code, reason = "failure", None, "PROCESS_START_ERROR"
    else:
        status, code, reason = "success", 0, "PROCESS_PASSED"
    return {"status": status, "exit_code": code, "result_reason": reason,
            "elapsed_seconds": perf_counter() - started}


def _not_run(status, reason):
    return {"status": status, "exit_code": None, "result_reason": reason,
            "elapsed_seconds": 0.0}
