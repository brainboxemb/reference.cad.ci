"""Copy verified snapshot files into a disposable consumer checkout."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
from zipfile import ZipFile

from .snapshot import SnapshotError, _paths, verify


STATE = ".reference/installed.json"


def install(archive: Path, root: Path, version: str, selected,
            *, check_only: bool = False, source_sha: str | None = None) -> tuple[str, ...]:
    """Preflight all selected files, then copy exact bytes; never delete files.

    An update is intended for a clean, disposable checkout. A write failure
    prevents the caller from committing the checkout; this is not a multi-file
    filesystem transaction.
    """
    if root.is_symlink() or not root.is_dir():
        raise SnapshotError("consumer root must be an existing regular directory")
    root = root.resolve()
    paths = _paths(selected)
    if any(path.split("/")[0].casefold() == ".reference" for path in paths):
        raise SnapshotError("reference state is locally owned")
    manifest = verify(archive, version=version, source_sha=source_sha)
    records = {row["path"]: row for row in manifest["files"]}
    if not set(paths) <= records.keys():
        raise SnapshotError("selected consumer path is not in the snapshot")
    old = _installed(root)
    if old and set(old) != set(paths):
        raise SnapshotError("installed file selection changed; explicit migration required")

    changes = []
    with ZipFile(archive) as source:
        for path in paths:
            row = records[path]
            data = source.read(path)
            if _hash(data) != row["sha256"]:
                raise SnapshotError(f"archive changed after verification: {path}")
            target = _destination(root, path)
            if _same(target, data, row["mode"]):
                continue
            if target.exists():
                previous = old.get(path)
                if (not previous or _hash(target.read_bytes()) != previous["sha256"]
                        or (os.name != "nt" and bool(target.stat().st_mode & 0o111)
                            != (previous["mode"] == "100755"))):
                    raise SnapshotError(f"local modification or unowned file: {path}")
            elif path in old:
                raise SnapshotError(f"previously installed file is missing: {path}")
            changes.append((path, target, data, row["mode"]))
    record = {
        "schema": 1, "version": version, "source_sha": manifest["source_sha"],
        "files": [records[path] for path in paths],
    }
    encoded = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
    state = _destination(root, STATE)
    if not _same(state, encoded, "100644"):
        changes.append((STATE, state, encoded, "100644"))
    if not check_only:
        for _, target, data, mode in changes:
            _atomic_write(target, data, mode)
    return tuple(path for path, _, _, _ in changes)


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _destination(root: Path, path: str) -> Path:
    target = root
    for part in path.split("/"):
        target = target / part
        if target.is_symlink():
            raise SnapshotError(f"symlink in destination: {path}")
        if target.exists() and target != root / path and not target.is_dir():
            raise SnapshotError(f"non-directory parent: {path}")
    if target.exists() and not target.is_file():
        raise SnapshotError(f"not a regular destination file: {path}")
    return target


def _installed(root: Path) -> dict:
    path = _destination(root, STATE)
    if not path.exists():
        return {}
    state = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or set(state) != {"schema", "version", "source_sha", "files"}
            or state["schema"] != 1 or not isinstance(state["files"], list)
            or not state["files"] or not all(isinstance(row, dict) for row in state["files"])):
        raise SnapshotError("invalid installed reference record")
    if any(set(row) != {"path", "sha256", "mode", "size", "version_header"} for row in state["files"]):
        raise SnapshotError("invalid installed reference file record")
    _paths([row["path"] for row in state["files"]])
    return {row["path"]: row for row in state["files"]}


def _same(target: Path, data: bytes, mode: str) -> bool:
    if not target.is_file() or target.read_bytes() != data:
        return False
    return os.name == "nt" or bool(target.stat().st_mode & 0o111) == (mode == "100755")


def _atomic_write(target: Path, data: bytes, mode: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".reference-", dir=target.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
        os.chmod(temporary, int(mode, 8) & 0o777)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
