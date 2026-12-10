"""Read-only snapshot CLI: assemble or verify."""

import argparse
import json
from pathlib import Path

from .snapshot import assemble, distribution_paths, verify
from .install import install


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("assemble")
    create.add_argument("--repository", type=Path, default=Path("."))
    create.add_argument("--source-sha", required=True)
    create.add_argument("--selection", type=Path, required=True,
                        help="JSON source paths or destination-to-source mapping")
    create.add_argument("--version", required=True)
    create.add_argument("--output", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("--archive", type=Path, required=True)
    check.add_argument("--version", required=True)
    check.add_argument("--source-sha")
    copy = commands.add_parser("install")
    copy.add_argument("--archive", type=Path, required=True)
    copy.add_argument("--root", type=Path, required=True)
    copy.add_argument("--version", required=True)
    copy.add_argument("--source-sha")
    copy.add_argument("--selection", type=Path, required=True)
    copy.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if args.command == "assemble":
        paths = json.loads(args.selection.read_text(encoding="utf-8"))
        manifest = assemble(args.repository, args.source_sha, args.version, paths, args.output)
    elif args.command == "verify":
        manifest = verify(args.archive, version=args.version, source_sha=args.source_sha)
    else:
        paths = json.loads(args.selection.read_text(encoding="utf-8"))
        if isinstance(paths, dict):
            paths = list(distribution_paths(paths))
        manifest = {"changed": install(args.archive, args.root, args.version, paths,
                                       check_only=args.check_only, source_sha=args.source_sha)}
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
