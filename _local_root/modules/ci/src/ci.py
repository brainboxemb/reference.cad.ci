"""Reference-only source qualification. Never import distributed CI tooling."""
import argparse
import json
import importlib.metadata
import os
from pathlib import Path
from time import perf_counter
import re
import subprocess
import sys
import tomllib

import yaml


def execute_all(root):
    root = root.resolve()
    start = perf_counter()
    modules = discover(root)
    # The local bootstrap uses the same pinned YAML dependency. Other module
    # requirements are installed together, once, if needed.
    requirements = dependencies(modules.values())
    if importlib.metadata.version("PyYAML") == "6.0.2":
        requirements = [r for r in requirements if r != "PyYAML==6.0.2"]
    install(requirements)
    failures = []
    rows = []
    suites = [("local-ci", root / "_local_root/modules/ci/tests"),
              ("local-pages", root / "_local_root/modules/pages/tests"), *modules.items()]
    for name, folder in suites:
        before = perf_counter()
        status = "success"
        try:
            if name.startswith("local-"):
                subprocess.run([sys.executable, "-m", "unittest", "discover", "-s",
                                str(folder), "-v"], cwd=root, check=True)
            else:
                test_module(root, folder)
        except subprocess.CalledProcessError:
            status = "failure"
            failures.append(name)
        rows.append({"suite": name, "status": status, "elapsed_seconds": perf_counter() - before})
    elapsed = perf_counter() - start
    output = root / "local-test-results.json"
    output.write_text(json.dumps({"schema": 1, "elapsed_seconds": elapsed, "suites": rows},
                                 indent=2) + "\n")
    print(f"Reference-local CI: {len(rows)} suites on one runner, {elapsed:.3f} s")
    if failures:
        raise SystemExit(1)


def execute(root, module):
    folder = discover(root)[module]
    install(dependencies([folder]))
    test_module(root, folder)


def discover(root):
    root = root.resolve()
    config = yaml.safe_load((root / "_local_root/ci.yml").read_text())
    if config != {"schema": 1, "modules_root": "modules"}:
        raise ValueError("invalid reference-local configuration")
    base = root / config["modules_root"]
    if base.is_symlink() or not base.is_dir():
        raise ValueError("invalid module root")
    modules = {}
    for folder in sorted(base.iterdir()):
        if folder.is_symlink():
            raise ValueError("symlink module root")
        if not folder.is_dir():
            continue
        project = folder / "pyproject.toml"
        if not project.is_file():
            # Pages is a separate Hugo fixture, not a Python package.
            continue
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", folder.name):
            raise ValueError("invalid module name")
        for path in (project, folder / "src", folder / "tests"):
            if path.is_symlink() or not path.exists():
                raise ValueError("incomplete or symlink module")
        if not (folder / "src").is_dir() or not (folder / "tests").is_dir():
            raise ValueError("missing module source or tests")
        if not any((folder / "tests").glob("test*.py")):
            raise ValueError("module has no tests")
        modules[folder.name] = folder
    if not modules:
        raise ValueError("no Python modules discovered")
    return modules


def dependencies(folders):
    result = []
    for folder in folders:
        with (folder / "pyproject.toml").open("rb") as stream:
            result.extend(tomllib.load(stream)["project"].get("dependencies", []))
    return list(dict.fromkeys(result))


def install(requirements):
    if requirements:
        subprocess.run([sys.executable, "-m", "pip", "install", *requirements], check=True)


def test_module(root, folder):
    env = dict(os.environ, PYTHONPATH=str(folder / "src"), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s",
                    str(folder / "tests"), "-v"], cwd=root.resolve(), env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--github-output", type=Path)
    run = commands.add_parser("run")
    run.add_argument("--module", required=True)
    commands.add_parser("test-all")
    args = parser.parse_args()
    if args.command == "plan":
        matrix = {"include": [{"module": name} for name in discover(args.root)]}
        value = json.dumps(matrix, separators=(",", ":"))
        print(value)
        if args.github_output:
            with args.github_output.open("a", encoding="utf-8") as stream:
                stream.write("matrix=" + value + "\n")
    elif args.command == "run":
        execute(args.root, args.module)
    else:
        execute_all(args.root)


if __name__ == "__main__":
    main()
