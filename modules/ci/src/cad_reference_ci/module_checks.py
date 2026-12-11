"""Plan and run repository-local shared module checks."""

import argparse
import json
from pathlib import Path

from .items import discover_modules, select, select_affected
from .roots import load_roots
from .runner import execute


def resolve_plan(repo: Path, changed=None, *, modules=None, product_owned=()) -> dict:
    """Return affected shared-module checks and one decision per owner."""
    if modules is None:
        modules = discover_modules(repo, load_roots(repo))
    selected, reasons = select_affected(modules, changed, product_owned=product_owned)
    return {
        "include": [{"module": item.id} for item in selected],
        "decisions": [
            {"subject": f"module:{item.id}",
             "selected": reasons[item.id] != "MODULE_UNCHANGED",
             "reason": reasons[item.id]}
            for item in modules
        ],
    }


def plan(repo: Path) -> dict:
    """Retain the existing full module matrix interface."""
    return {"include": resolve_plan(repo)["include"]}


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
