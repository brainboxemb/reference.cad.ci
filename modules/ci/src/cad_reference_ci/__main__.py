"""Inspect the shared root plan; no product execution."""
import argparse
import json
from pathlib import Path

from .roots import load_roots


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", type=Path, default=Path("."))
    parser.add_argument("--scope", required=True, choices=["main", "test", "dev", "exp"])
    parser.add_argument("--changed", nargs="*", default=None)
    args = parser.parse_args()
    roots = load_roots(args.repository)
    selected = roots.projects if args.changed is None else roots.affected(args.changed)
    print(json.dumps({"projects": [
        {"id": p.id, "path": str(p.path), "profile": p.profile,
         "output": str(roots.output_path(args.scope, p.id))}
        for p in selected]}, indent=2))


if __name__ == "__main__":
    main()
