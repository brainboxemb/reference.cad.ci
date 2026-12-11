"""Execute selected Python module tests from source (SCPF runner baseline)."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import subprocess
import sys
import tomllib

from .roots import ConfigError, contained, relative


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


def plan_rust_inputs(root, config, selected):
    """Resolve existing Rust runner requirements without provisioning work."""
    root = Path(root).resolve()
    policy = config.get("runner")
    actions = config.get("actions")
    toolchain = config.get("toolchain")
    if (not root.is_dir() or not isinstance(policy, dict)
            or not isinstance(actions, dict) or not isinstance(toolchain, dict)):
        raise ConfigError("invalid runner configuration")
    known = set(actions)
    chosen = _action_set(selected, known)
    if len(chosen) != len(selected):
        raise ConfigError("duplicate selected runner actions")
    rust_actions = _action_set(policy.get("rust_actions"), known)
    rust = toolchain.get("rust")
    if not isinstance(rust, str) or not rust:
        raise ConfigError("missing Rust toolchain identity")

    cache_paths = _selected_values(policy, "input_caches", "paths", chosen, known)
    workspaces = _selected_values(policy, "rust_workspaces", "paths", chosen, known)
    packages = _selected_values(policy, "linux_packages", "packages", chosen, known)
    artifact = policy.get("artifact", {})
    if not isinstance(artifact, dict):
        raise ConfigError("invalid artifact declaration")
    artifact_actions = _action_set(artifact.get("actions", []), known)
    artifact_paths = _strings(artifact.get("paths", []), "artifact paths")
    artifact_name = _strings([artifact.get("name", "build")], "artifact name")[0]
    return {
        "rust_enabled": bool(chosen.intersection(rust_actions)),
        "rust": rust,
        "input_key": _input_key(root, policy.get("cache_inputs", [])),
        "cache_paths": cache_paths,
        "rust_workspaces": list(dict.fromkeys([". -> target", *workspaces])),
        "linux_packages": packages,
        "evidence_paths": _strings(policy.get("evidence_paths"), "evidence paths"),
        "artifact_paths": artifact_paths if chosen.intersection(artifact_actions) else [],
        "artifact_name": artifact_name,
    }


def plan_shared_input_cache(root, config, selected, ordinary):
    """Resolve the existing optional shared cache key without restoring it."""
    root = Path(root).resolve()
    policy = config.get("runner")
    actions = config.get("actions")
    if not root.is_dir() or not isinstance(policy, dict) or not isinstance(actions, dict):
        raise ConfigError("invalid runner configuration")
    known = set(actions)
    chosen = _action_set(selected, known)
    if len(chosen) != len(selected):
        raise ConfigError("duplicate selected runner actions")
    group = policy.get("shared_input_cache")
    if group is None or group == {}:
        return "", []
    if not isinstance(group, dict):
        raise ConfigError("invalid shared input cache")
    if not chosen.intersection(_action_set(group.get("actions"), known)):
        return "", []

    paths = _strings(group.get("paths"), "shared cache paths")
    if not paths or len(set(paths)) != len(paths):
        raise ConfigError("invalid shared input cache paths")
    ordinary_paths = [PurePosixPath(name) for name in _strings(ordinary, "ordinary cache paths")]
    for name in paths:
        path = relative(name)
        if len(path.parts) < 2 or path.parts[0] != ".cache" or any(c in name for c in "*?[]"):
            raise ConfigError("shared cache requires exact relative .cache paths")
        if any(path == other or path in other.parents or other in path.parents
               for other in ordinary_paths):
            raise ConfigError("shared and ordinary cache paths overlap")
    fields = _strings(group.get("identity"), "shared cache identity fields")
    if not fields or len(set(fields)) != len(fields):
        raise ConfigError("missing or duplicate shared cache identity")
    values = {field: _cache_identity_value(config, field) for field in fields}
    name = _strings([group.get("name")], "shared cache name")[0]
    identity = {"name": name, "paths": paths, "identity": values}
    files = _strings(group.get("identity_files", []), "shared cache identity files")
    if len(set(files)) != len(files):
        raise ConfigError("duplicate shared cache identity file")
    if files:
        identity["files"] = {name: _cache_file_digest(root, name) for name in files}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()
    return key, paths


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


def _strings(values, label):
    if (not isinstance(values, (list, tuple))
            or not all(isinstance(value, str) and value
                       and not any(char in value for char in "\r\n\0")
                       for value in values)):
        raise ConfigError(f"invalid {label}")
    return list(values)


def _action_set(values, known):
    names = _strings(values, "runner action selection")
    if any(name not in known for name in names):
        raise ConfigError("unknown runner action")
    return set(names)


def _selected_values(policy, key, field, selected, known):
    groups = policy.get(key, [])
    if not isinstance(groups, list):
        raise ConfigError(f"invalid runner groups: {key}")
    values = []
    for group in groups:
        if not isinstance(group, dict):
            raise ConfigError(f"invalid runner group: {key}")
        actions = _action_set(group.get("actions"), known)
        entries = _strings(group.get(field), key)
        if selected.intersection(actions):
            values.extend(entries)
    return list(dict.fromkeys(values))


def _input_key(root, paths):
    fingerprint = hashlib.sha256()
    for name in _strings(paths, "cache inputs"):
        path = contained(root, relative(name))
        try:
            if not path.is_file():
                raise ConfigError(f"missing regular cache input: {name}")
            fingerprint.update(name.encode("utf-8") + b"\0" + path.read_bytes())
        except OSError as exc:
            raise ConfigError(f"cannot read cache input: {name}") from exc
    return fingerprint.hexdigest()


def _cache_identity_value(config, field):
    value = config
    for part in field.split("."):
        if not part or not isinstance(value, dict) or part not in value:
            raise ConfigError(f"unknown shared cache identity field: {field}")
        value = value[part]
    if not isinstance(value, str) or not value:
        raise ConfigError("shared cache identity must be a nonempty string")
    return value


def _cache_file_digest(root, name):
    path = contained(root, relative(name))
    try:
        if not path.is_file():
            raise ConfigError(f"missing regular shared cache identity file: {name}")
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise ConfigError(f"cannot read shared cache identity file: {name}") from exc
