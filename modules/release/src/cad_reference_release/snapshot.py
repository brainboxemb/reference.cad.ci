"""Assemble and verify a deterministic, explicitly selected reference snapshot."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import stat
import subprocess
from zipfile import ZIP_STORED, ZipFile, ZipInfo


MANIFEST = "reference-manifest.json"
REFERENCE = "brainboxemb/reference.cad.ci"
_VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
_SHA = re.compile(r"[0-9a-f]{40}")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_PATH = re.compile(r"[A-Za-z0-9._/-]+")
_CODING = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+")
_MAX_FILE = 64 * 1024 * 1024
_MAX_TOTAL = 256 * 1024 * 1024
_WINDOWS_NAMES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
}


class SnapshotError(ValueError):
    """Invalid source, distribution selection or snapshot."""


def assemble(repo: Path, sha: str, version: str, paths, output: Path) -> dict:
    """Write a deterministic distribution archive from the selected commit."""
    version, sha = _version(version), _source_sha(sha)
    mapping = distribution_paths(paths)
    source = read_source(repo, sha, list(mapping.values()))
    stamped = {}
    records = []
    total = 0
    for path, original in mapping.items():
        mode, raw = source[original]
        data, marker = stamp(path, raw, version)
        total += len(data)
        if len(data) > _MAX_FILE or total > _MAX_TOTAL:
            raise SnapshotError("stamped snapshot exceeds size limit")
        stamped[path] = (mode, data)
        records.append({
            "path": path, "sha256": _digest(data), "mode": mode,
            "size": len(data), "version_header": marker,
        })
    manifest = {
        "schema": 1, "reference": REFERENCE, "version": version,
        "source_sha": sha, "files": records,
    }
    encoded = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if len(encoded) + total > _MAX_TOTAL:
        raise SnapshotError("snapshot including manifest exceeds size limit")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Refuse to replace an already assembled snapshot.
    with ZipFile(output, "x") as archive:
        _zip_write(archive, MANIFEST, encoded)
        for path, (mode, data) in stamped.items():
            _zip_write(archive, path, data, mode)
    verify(output, version=version, source_sha=sha)
    return manifest


def verify(archive_path: Path, *, version: str, source_sha: str | None = None) -> dict:
    """Verify the entire archive before any consumer writes; never extract it."""
    version = _version(version)
    if source_sha is not None:
        _source_sha(source_sha)
    with ZipFile(archive_path) as archive:
        items = archive.infolist()
        names = [item.filename for item in items]
        if len(names) != len(set(names)) or MANIFEST not in names:
            raise SnapshotError("missing manifest or duplicate ZIP members")
        if (any(item.is_dir() or item.file_size > _MAX_FILE for item in items)
                or sum(item.file_size for item in items) > _MAX_TOTAL):
            raise SnapshotError("unexpected directory or oversized snapshot")
        manifest = json.loads(archive.read(MANIFEST), object_pairs_hook=_unique_json)
        if (not isinstance(manifest, dict)
                or set(manifest) != {"schema", "reference", "version", "source_sha", "files"}
                or type(manifest["schema"]) is not int or manifest["schema"] != 1
                or manifest["reference"] != REFERENCE or manifest["version"] != version):
            raise SnapshotError("manifest identity or schema mismatch")
        sha = _source_sha(manifest["source_sha"])
        if source_sha is not None and sha != source_sha:
            raise SnapshotError("manifest source revision mismatch")
        rows = manifest["files"]
        if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
            raise SnapshotError("invalid manifest file list")
        if any(set(row) != {"path", "sha256", "mode", "size", "version_header"} for row in rows):
            raise SnapshotError("invalid manifest record")
        paths = _paths([row["path"] for row in rows])
        if set(names) != set(paths) | {MANIFEST}:
            raise SnapshotError("archive members do not match manifest")
        for row in rows:
            path = row["path"]
            item = archive.getinfo(path)
            mode = item.external_attr >> 16
            if (row["mode"] not in {"100644", "100755"} or not stat.S_ISREG(mode)
                    or mode != int(row["mode"], 8)
                    or type(row["size"]) is not int or row["size"] != item.file_size
                    or type(row["version_header"]) is not bool
                    or not isinstance(row["sha256"], str)
                    or not _DIGEST.fullmatch(row["sha256"])):
                raise SnapshotError(f"invalid metadata: {path}")
            data = archive.read(item)
            if _digest(data) != row["sha256"]:
                raise SnapshotError(f"hash mismatch: {path}")
            if row["version_header"]:
                marker = f"Reference: {REFERENCE}; Reference-Version: {version}".encode()
                if marker not in data:
                    raise SnapshotError(f"version header missing: {path}")
    return manifest


def distribution_paths(selection):
    """Map consumer destination to exact tracked source; legacy lists remain valid."""
    if isinstance(selection, dict):
        targets = _paths(list(selection))
        sources = _paths(list(selection.values()))
        if len(targets) != len(sources):
            raise SnapshotError("duplicate distribution source")
        result = {target: selection[target] for target in targets}
    else:
        result = {path: path for path in _paths(selection)}
    for target, source in result.items():
        if (source.split("/")[0].casefold() == "_local_root"
                or target.split("/")[0].casefold() == "_local_root"
                or source.casefold().startswith(".github/workflows/")):
            raise SnapshotError("reference-local infrastructure is not distributable")
        if target != source:
            if (not target.startswith(".github/workflows/")
                    or source != "workflows/" + target.removeprefix(".github/workflows/")):
                raise SnapshotError("unsupported distribution relocation")
        elif source.startswith("workflows/"):
            raise SnapshotError("consumer workflow must be mapped to .github/workflows")
    return result


def read_source(repo: Path, sha: str, paths) -> dict[str, tuple[str, bytes]]:
    """Read tracked regular files from an exact commit, not the working tree."""
    sha, paths = _source_sha(sha), _paths(paths)
    if _git(repo, "rev-parse", "--verify", sha + "^{commit}").decode().strip() != sha:
        raise SnapshotError("source SHA is not a commit")
    raw = _git(repo, "ls-tree", "-r", "-z", sha, "--", *paths)
    selected = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode("ascii").split()
        path = name.decode("utf-8")
        if path not in paths or mode not in {"100644", "100755"} or kind != "blob":
            raise SnapshotError(f"not an explicitly selected regular file: {path}")
        selected[path] = (mode, oid)
    if set(selected) != set(paths):
        raise SnapshotError("some selected files are missing from the source commit")
    request = "".join(selected[path][1] + "\n" for path in paths).encode("ascii")
    stream = io.BytesIO(_git(repo, "cat-file", "--batch", data=request))
    result = {}
    total = 0
    for path in paths:
        mode, oid = selected[path]
        header = stream.readline().decode("ascii").split()
        if len(header) != 3 or header[:2] != [oid, "blob"]:
            raise SnapshotError(f"unexpected blob response for {path}")
        size = int(header[2])
        total += size
        if size > _MAX_FILE or total > _MAX_TOTAL:
            raise SnapshotError("snapshot exceeds size limit")
        body = stream.read(size)
        if len(body) != size or stream.read(1) != b"\n":
            raise SnapshotError(f"truncated blob: {path}")
        result[path] = (mode, body)
    if stream.read(1):
        raise SnapshotError("unexpected additional blob data")
    return result


def stamp(path: str, data: bytes, version: str) -> tuple[bytes, bool]:
    """Insert a version marker without moving syntax-sensitive preambles."""
    version = _version(version)
    style = _header_style(path)
    if style is None:
        return data, False
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SnapshotError(f"expected UTF-8 text: {path}") from exc
    bom = b"\xef\xbb\xbf" if data.startswith(b"\xef\xbb\xbf") else b""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    index = 0
    suffix = Path(path).suffix.lower()
    if lines and lines[0].startswith("#!"):
        index = 1
    if suffix == ".py":
        for position, line in enumerate(lines[:2]):
            if _CODING.match(line):
                index = max(index, position + 1)
    if suffix in {".md", ".html", ".htm"} and lines:
        first = lines[0].strip()
        if first in {"---", "+++"}:
            closing = {first, "..."} if first == "---" else {first}
            index = next(
                (i + 1 for i, line in enumerate(lines[1:], 1) if line.strip() in closing),
                0,
            )
            if not index:
                raise SnapshotError(f"unterminated front matter: {path}")
        elif first.startswith("{"):
            # Hugo JSON front matter has no delimiter that can safely be assumed.
            return data, False
        elif first.lower().startswith("<!doctype "):
            if not first.endswith(">"):
                return data, False
            index = 1
    if suffix == ".css" and lines and lines[0].lstrip().lower().startswith("@charset"):
        if not lines[0].rstrip().endswith(";"):
            return data, False
        index = 1
    marker = f"Reference: {REFERENCE}; Reference-Version: {version}"
    if style == "html":
        header = f"<!-- {marker} -->"
    elif style == "css":
        header = f"/* {marker} */"
    else:
        header = f"{style} {marker}"
    before = "".join(lines[:index])
    if before and not before.endswith(("\n", "\r")):
        before += newline
    return bom + (before + header + newline + "".join(lines[index:])).encode("utf-8"), True


def _version(version: str) -> str:
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise SnapshotError("reference version must be MAJOR.MINOR.PATCH")
    return version


def _source_sha(sha: str) -> str:
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise SnapshotError("source must be an exact lowercase 40-character commit SHA")
    return sha


def _path(path: str) -> str:
    if not isinstance(path, str) or not _PATH.fullmatch(path):
        raise SnapshotError(f"unsupported snapshot path: {path!r}")
    for part in path.split("/"):
        if (part in {"", ".", ".."} or part.casefold() == ".git" or part.endswith(".")
                or part.split(".")[0].upper() in _WINDOWS_NAMES):
            raise SnapshotError(f"unsafe snapshot path: {path!r}")
    if path.casefold() == MANIFEST.casefold() or path.split("/")[0].casefold() == ".git":
        raise SnapshotError(f"reserved snapshot path: {path!r}")
    return path


def _paths(paths) -> tuple[str, ...]:
    if not isinstance(paths, (tuple, list)) or not paths:
        raise SnapshotError("provide a nonempty explicit file list")
    result = sorted(_path(path) for path in paths)
    folded = {path.casefold() for path in result}
    if len(folded) != len(result):
        raise SnapshotError("duplicate or case-colliding snapshot paths")
    for path in folded:
        parts = path.split("/")
        if any("/".join(parts[:index]) in folded for index in range(1, len(parts))):
            raise SnapshotError("snapshot file and directory paths collide")
    return tuple(result)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(repo: Path, *args: str, data: bytes | None = None) -> bytes:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args], input=data, capture_output=True,
            check=True,
        ).stdout
    except subprocess.CalledProcessError as exc:
        raise SnapshotError(exc.stderr.decode("utf-8", errors="replace")) from exc


def _header_style(path: str) -> str | None:
    name = Path(path).name
    suffix = Path(path).suffix.lower()
    if suffix in {".py", ".yml", ".yaml", ".toml", ".sh", ".ps1"} or name == ".gitignore":
        return "#"
    if suffix in {".md", ".html", ".htm"}:
        return "html"
    if suffix == ".css":
        return "css"
    if suffix in {".rs", ".js", ".ts", ".go"} or name == "go.mod":
        return "//"
    return None


def _zip_write(archive: ZipFile, path: str, data: bytes, mode: str = "100644") -> None:
    item = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
    item.create_system = 3
    item.external_attr = int(mode, 8) << 16
    item.compress_type = ZIP_STORED
    archive.writestr(item, data)


def _unique_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SnapshotError(f"duplicate manifest key: {key}")
        result[key] = value
    return result
