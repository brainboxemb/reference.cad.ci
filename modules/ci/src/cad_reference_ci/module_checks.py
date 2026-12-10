"""Plan and run repository-local shared module checks."""

import argparse
import json
from pathlib import Path

from .items import discover_modules, select
from .roots import load_roots
from .runner import execute


def plan(repo: Path) -> dict:
    modules = discover_modules(repo, load_roots(repo))
    return {"include": [{"module": item.id} for item in modules]}


def run(repo: Path, module_ids=None):
    """Run selected shared modules in one environment."""
    modules = discover_modules(repo, load_roots(repo))
    execute(select(modules, module_ids))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", type=Path, default=Path("."))
    commands = parser.add_subparsers(dest="command", required=True)
    discover = commands.add_parser("plan")
    discover.add_argument("--github-output", type=Path)
    execute_parser = commands.add_parser("run")
    execute_parser.add_argument("--module", required=True)
    args = parser.parse_args()
    if args.command == "plan":
        matrix = plan(args.repository)
        print(json.dumps(matrix, indent=2))
        if args.github_output:
            with args.github_output.open("a", encoding="utf-8") as stream:
                stream.write("matrix=" + json.dumps(matrix, separators=(",", ":")) + "\n")
                stream.write("count=" + str(len(matrix["include"])) + "\n")
    else:
        run(args.repository, (args.module,))


if __name__ == "__main__":
    main()
