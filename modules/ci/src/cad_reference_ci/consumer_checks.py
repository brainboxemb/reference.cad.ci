"""Execute an independently verified consumer selection on one isolated runner."""

import hashlib
import subprocess
from time import perf_counter

from . import changes, jobs, project_checks, runner
from .items import select
from .roots import ConfigError, contained, relative


def resolve_execution(root, roots, modules, module_plan, host_plan):
    """Describe the exact selected execution inputs without running anything."""
    selected = select(modules, [row["module"] for row in module_plan["include"]])
    projects = project_checks.required_owners(
        root, roots, [row["project"] for row in host_plan["include"]])
    requests, dependencies = runner.resolve_dependencies(selected)
    checks = [
        _check(root, f"module:{module.id}", root,
               module.root / "src", module.root / "tests",
               requires=("module-setup",) if requests[module.id] else ())
        for module in selected
    ]
    checks.extend(_check(root, f"project:{ident}:host-tests", *owner)
                  for ident, owner in projects.items())
    return {"scheduler": "local", "fail_fast": False,
            "dependencies": list(dependencies),
            "checks": checks}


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
    decisions = [
        ("module", row["subject"].removeprefix("module:"), row["selected"], row["reason"])
        for row in plan["modules"]["decisions"]
    ] + [
        ("project", row["project"], row["selected"], row["reason"])
        for row in plan["host_checks"]["decisions"]
    ]
    if list(work) != [_subject(kind, ident) for kind, ident, selected, _ in decisions if selected]:
        raise ConfigError("verified selection does not match executable owners")
    identity = {"source_sha": plan["source"]["checkout_sha"],
                "plan_sha256": plan["plan_sha256"],
                "policy_target_sha": policy["target_sha"]}
    _require_identity(root, plan)
    output.mkdir(parents=True, exist_ok=False)
    records = {}
    _write_record(output, records, "consumer-plan.json", plan)
    _write_record(output, records, "policy.json", policy)
    setup = _setup(dependencies)
    _require_identity(root, plan)
    _write_record(output, records, "setup.json", {
        "schema": 1, "kind": "consumer-setup-result", **identity,
        "dependencies": list(dependencies), **setup,
    })

    results = []
    for kind, ident, selected, reason in decisions:
        subject = _subject(kind, ident)
        if not selected:
            outcome = _not_run("skipped", "NOT_SELECTED")
        elif "module-setup" in prerequisites[subject] and setup["status"] == "failure":
            outcome = _not_run("blocked", "MODULE_SETUP_FAILED")
        else:
            _require_identity(root, plan)
            cwd, source, tests = work[subject]
            outcome = _invoke(runner.execute_python_tests, source, tests, cwd=cwd)
            _require_identity(root, plan)
        receipt_path = f"checks/{kind}/{ident}/result.json"
        _write_record(output, records, receipt_path, {
            "schema": 1, "kind": "consumer-check-result", **identity,
            "subject": subject, "selected": selected, "selection_reason": reason,
            **outcome,
        })
        results.append({"subject": subject, "status": outcome["status"],
                        "receipt": receipt_path})

    _require_identity(root, plan)
    _require_records(output, records)
    failed = setup["status"] == "failure" or any(
        result["status"] not in ("success", "skipped") for result in results)
    result = {
        "schema": 1, "kind": "consumer-result", **identity,
        "conclusion": "failure" if failed else "success",
        "selected_count": len(work), "checks": results,
        "setup_receipt": "setup.json",
        "elapsed_seconds": perf_counter() - started,
    }
    jobs.write_new(output / "consumer-result.json", result)
    return result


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
            if (path.stat().st_size != size
                    or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
                raise ConfigError(f"consumer evidence changed: {name}")
    except OSError as exc:
        raise ConfigError("cannot verify consumer evidence") from exc


def _require_identity(root, plan):
    changes.require_execution_checkout(root, plan["source"]["checkout_sha"])
    changes.require_configuration(root, plan["configuration"])


def _setup(dependencies):
    if not dependencies:
        return _not_run("skipped", "NO_MODULE_DEPENDENCIES")
    return _invoke(runner.install_dependencies, dependencies)


def _invoke(operation, *args, **kwargs):
    started = perf_counter()
    try:
        operation(*args, **kwargs)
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
