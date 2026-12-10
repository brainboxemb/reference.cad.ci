"""Execute selected Python module tests from source (SCPF runner baseline)."""
import os
import subprocess
import sys
import tomllib


def selected_dependencies(modules):
    dependencies = []
    for module in modules:
        with (module.root / "pyproject.toml").open("rb") as stream:
            project = tomllib.load(stream)["project"]
        dependencies.extend(project.get("dependencies", []))
    return tuple(dict.fromkeys(dependencies))


def install_dependencies(dependencies):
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
        )


def _source_env(owner):
    env = dict(os.environ)
    source = str((owner.root / "src").resolve())
    previous = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = source + (
        os.pathsep + previous if previous else ""
    )
    return env


def execute(modules):
    install_dependencies(selected_dependencies(modules))

    for module in modules:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                str(module.root / "tests"),
                "-v",
            ],
            env=_source_env(module),
            check=True,
        )

