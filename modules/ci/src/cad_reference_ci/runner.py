"""Execute selected Python module tests from source (SCPF runner baseline)."""
import os
import platform
import subprocess
import sys
import tomllib

from .roots import ConfigError


def execute(modules):
    install_dependencies(selected_dependencies(modules))

    failures = []
    for module in modules:
        try:
            execute_python_tests(module.root / "src", module.root / "tests")
        except (subprocess.CalledProcessError, OSError) as exc:
            print(f"Module {module.id} failed: {exc}", file=sys.stderr, flush=True)
            failures.append(exc)
    if failures:
        # Keep the existing raising interface, but do not stop independent tests.
        raise failures[0]


def execute_python_tests(source, tests, *, cwd=None, pattern=None, timeout=None):
    """Reuse the local-source unittest invocation for module and project owners."""
    command = [sys.executable, "-m", "unittest", "discover", "-s", str(tests), "-v"]
    if pattern is not None:
        command.extend(["-p", pattern])
    subprocess.run(
        command,
        env=_source_env(source),
        cwd=cwd,
        check=True,
        timeout=timeout,
    )


def runtime_identity():
    """Observe the interpreter and host used by the local Python runner."""
    return {"implementation": sys.implementation.name,
            "python_version": platform.python_version(),
            "cache_tag": sys.implementation.cache_tag,
            "platform": sys.platform, "machine": platform.machine()}


def selected_dependencies(modules):
    return resolve_dependencies(modules)[1]


def resolve_dependencies(modules):
    """Return each module's declared requirements and the combined request."""
    requests = {}
    dependencies = []
    for module in modules:
        try:
            with (module.root / "pyproject.toml").open("rb") as stream:
                project = tomllib.load(stream)["project"]
            declared = project.get("dependencies", [])
        except (OSError, KeyError, AttributeError, ValueError) as exc:
            raise ConfigError(f"invalid Python dependency metadata: {module.id}") from exc
        if not isinstance(declared, list) or not all(
                isinstance(value, str) and value.strip() == value and value
                and not value.startswith("-") for value in declared):
            raise ConfigError(f"invalid Python dependency request: {module.id}")
        requests[module.id] = tuple(dict.fromkeys(declared))
        dependencies.extend(declared)
    return requests, tuple(dict.fromkeys(dependencies))


def install_dependencies(dependencies, *, timeout=None):
    if dependencies:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                *dependencies,
            ],
            check=True,
            timeout=timeout,
        )


def _source_env(source):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    source = str(source.resolve())
    previous = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = source + (
        os.pathsep + previous if previous else ""
    )
    return env
