"""Append a validated diagnostic record to an isolated local Git LOG archive.

Pilot only: a bare repository on the local filesystem, no remote push.
Use the existing CBPF evidence publisher's alternate-index/commit-tree
pattern, with a compare-and-swap ref update. No product qualification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .record import EvidenceError, _encoded, positive, repository_name
from .receipt import _unique

_REF = "refs/heads/log"
_ZERO = "0" * 40
_NAME = re.compile(
    r"(?:[0-9]{8}T[0-9]{6}Z|unknown-time)_(?:[0-9]{4,}s|unknown-duration)_"
    r"(?:pr_(?:[1-9][0-9]*|unknown)|main|dev|exp|test|other)_"
    r"[a-z0-9][a-z0-9_-]*_[1-9][0-9]*_a[1-9][0-9]*"
)
_REQUIRED = {"configuration.json", "plan.json", "decisions.json", "timing.json",
             "results.json", "summary.md"}
_OPTIONAL = {"producer-receipt.json"}
_LIMIT = 1024 * 1024
_INDEX_LIMIT = 8 * 1024 * 1024
_SCOPE = re.compile(r"_local_root|fixtures/[a-z0-9][a-z0-9_-]{0,63}")
_WORKFLOW = re.compile(r"\.github/workflows/[a-zA-Z0-9_-]+\.ya?ml")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _json(data):
    try:
        return json.loads(data, object_pairs_hook=_unique)
    except (ValueError, UnicodeError, RecursionError):
        raise EvidenceError("invalid archive JSON") from None


def _read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > _LIMIT:
        raise EvidenceError("invalid or oversized record file")
    with path.open("rb") as stream:
        data = stream.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise EvidenceError("record file exceeds size limit")
    return data


def _identity(manifest):
    repo_id = positive(manifest.get("repository_id"))
    run = positive(manifest.get("run_id"))
    attempt = positive(manifest.get("attempt"))
    return f"{repo_id}/{run}/{attempt}"


def _name(value, identity):
    if (not isinstance(value, str) or len(value) > 240 or not _NAME.fullmatch(value)
            or not value.endswith(f"_{identity.split('/')[1]}_a{identity.split('/')[2]}")):
        raise EvidenceError("invalid record directory name")
    return value


def load_candidate(folder):
    """Check exact file inventory and digest before constructing Git objects."""
    if folder.is_symlink() or not folder.is_dir():
        raise EvidenceError("candidate must be a regular directory")
    raw_manifest = _read(folder / "manifest.json")
    manifest = _json(raw_manifest)
    if (not isinstance(manifest, dict) or type(manifest.get("schema")) is not int
            or manifest["schema"] != 1 or manifest.get("kind") != "run-evidence"):
        raise EvidenceError("invalid record manifest")
    repository_name(manifest.get("repository"))
    identity = _identity(manifest)
    name = _name(manifest.get("display_name"), identity)
    if folder.name != name:
        raise EvidenceError("candidate directory differs from manifest")
    rows = manifest.get("files")
    if not isinstance(rows, list) or not len(_REQUIRED) <= len(rows) <= len(_REQUIRED | _OPTIONAL):
        raise EvidenceError("invalid record inventory")
    contents = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"path", "size", "sha256"}:
            raise EvidenceError("invalid record member")
        path = row["path"]
        if not isinstance(path, str) or path not in _REQUIRED | _OPTIONAL or path in contents:
            raise EvidenceError("unexpected record member")
        data = _read(folder / path)
        if type(row["size"]) is not int or row["size"] != len(data) or row["sha256"] != _digest(data):
            raise EvidenceError("record member digest or size mismatch")
        if path.endswith(".json"):
            _json(data)
        contents[path] = data
    if not _REQUIRED <= set(contents) or {p.name for p in folder.iterdir()} != set(contents) | {"manifest.json"}:
        raise EvidenceError("candidate inventory differs from manifest")
    contents["manifest.json"] = raw_manifest
    entry = {"path": f"runs/{name}", "manifest_sha256": _digest(raw_manifest)}
    return identity, manifest, entry, contents


def scope_mapping(values):
    """Validate reviewed workflow-to-archive scope declarations."""
    mapping = {}
    for value in values:
        workflow, separator, scope = value.partition("=")
        if (not separator or not _WORKFLOW.fullmatch(workflow)
                or not _SCOPE.fullmatch(scope) or workflow in mapping):
            raise EvidenceError("invalid or duplicate archive scope mapping")
        mapping[workflow] = scope
    return mapping


def _entry_scope(path, identity):
    scope, separator, name = path.rpartition("/runs/")
    if separator:
        if not _SCOPE.fullmatch(scope):
            raise EvidenceError("invalid archive scope")
    elif path.startswith("runs/"):
        scope, name = "", path[5:]
    else:
        raise EvidenceError("invalid archive entry path")
    _name(name, identity)
    return scope


class LocalArchive:
    """Isolated bare Git archive. The only modified ref is refs/heads/log."""

    def __init__(self, repo, *, scopes=()):
        self.scopes = scope_mapping(scopes)
        self.repo = repo.resolve()
        if self._git("rev-parse", "--is-bare-repository") != b"true\n":
            raise EvidenceError("archive pilot requires a bare Git repository")
        if self._git("rev-parse", "--show-object-format").strip() != b"sha1":
            raise EvidenceError("archive pilot requires SHA-1 Git object identities")

    def _invoke(self, *args, data=None, env=None):
        return subprocess.run(
            ["git", "-C", str(self.repo), *args], input=data, capture_output=True,
            env=env, check=False,
        )

    def _git(self, *args, data=None, env=None):
        result = self._invoke(*args, data=data, env=env)
        if result.returncode:
            raise EvidenceError(f"Git archive operation failed: {args[0]}")
        return result.stdout

    def head(self):
        result = self._invoke("rev-parse", "--verify", "--quiet", _REF)
        if result.returncode == 1 and not result.stdout:
            return None
        value = result.stdout.decode("ascii").strip()
        if result.returncode or not re.fullmatch(r"[0-9a-f]{40}", value):
            raise EvidenceError("invalid archive ref")
        return value

    def _blob(self, commit, path, limit):
        object_name = f"{commit}:{path}"
        size = int(self._git("cat-file", "-s", object_name))
        if size > limit:
            raise EvidenceError("archive blob exceeds size limit")
        return self._git("show", object_name)

    def _index(self, parent, repo_id):
        if parent is None:
            return {"schema": 1, "repository_id": repo_id, "runs": {}}
        value = _json(self._blob(parent, "index.json", _INDEX_LIMIT))
        if (not isinstance(value, dict) or set(value) != {"schema", "repository_id", "runs"}
                or type(value["schema"]) is not int or value["schema"] != 1
                or type(value["repository_id"]) is not int or value["repository_id"] != repo_id
                or not isinstance(value["runs"], dict)):
            raise EvidenceError("invalid archive index or repository identity")
        paths = set()
        for key, entry in value["runs"].items():
            if (not isinstance(key, str)
                    or not re.fullmatch(rf"{repo_id}/[1-9][0-9]*/[1-9][0-9]*", key)
                    or not isinstance(entry, dict) or set(entry) != {"path", "manifest_sha256"}
                    or not isinstance(entry["path"], str)
                    or not isinstance(entry["manifest_sha256"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", entry["manifest_sha256"])):
                raise EvidenceError("invalid archive index entry")
            scope = _entry_scope(entry["path"], key)
            if scope and scope not in self.scopes.values():
                raise EvidenceError("existing archive scope is not configured")
            if entry["path"] in paths:
                raise EvidenceError("duplicate archive path")
            paths.add(entry["path"])
        prior_map = self._invoke("cat-file", "-e", f"{parent}:scope-map.json")
        if prior_map.returncode == 0:
            declared = _json(self._blob(parent, "scope-map.json", _INDEX_LIMIT))
            if (not isinstance(declared, dict) or not declared
                    or any(self.scopes.get(workflow) != scope for workflow, scope in declared.items())):
                raise EvidenceError("existing archive scope mapping cannot be changed")
        else:
            declared = {}
            if any(_entry_scope(entry["path"], key) for key, entry in value["runs"].items()):
                raise EvidenceError("scoped archive is missing its mapping")
        for scope, scoped in self._scope_indexes(value).items():
            if (scope in declared.values() or scoped["runs"]) and _json(
                    self._blob(parent, f"{scope}/index.json", _INDEX_LIMIT)) != scoped:
                raise EvidenceError("scope index differs from repository index")
        return value

    def _scope_indexes(self, index):
        return {scope: {"schema": 1, "repository_id": index["repository_id"],
                        "runs": {key: entry for key, entry in index["runs"].items()
                                 if _entry_scope(entry["path"], key) == scope}}
                for scope in sorted(set(self.scopes.values()))}

    def _scope(self, manifest):
        if not self.scopes:
            return ""
        scope = self.scopes.get(manifest.get("workflow_path"))
        if scope is None:
            raise EvidenceError("workflow has no reviewed archive scope")
        return scope

    def _scoped_entry(self, manifest, entry):
        scope = self._scope(manifest)
        return {**entry, "path": f"{scope}/{entry['path']}"} if scope else entry

    def read_record(self, commit, identity, entry):
        """Read and validate one indexed record at an immutable commit."""
        scope = _entry_scope(entry["path"], identity)
        paths = self._git("ls-tree", "-r", "--name-only", commit, "--",
                          entry["path"]).decode().splitlines()
        prefix = entry["path"] + "/"
        names = [path.removeprefix(prefix) for path in paths]
        allowed = _REQUIRED | _OPTIONAL | {"manifest.json"}
        if not set(names) <= allowed or not (_REQUIRED | {"manifest.json"}) <= set(names):
            raise EvidenceError("invalid stored record inventory")
        with tempfile.TemporaryDirectory(prefix="log-read-") as tmp:
            folder = Path(tmp) / entry["path"].split("/")[-1]
            folder.mkdir()
            for name in names:
                (folder / name).write_bytes(self._blob(commit, prefix + name, _LIMIT))
            actual, manifest, flat, contents = load_candidate(folder)
        if actual != identity or flat["manifest_sha256"] != entry["manifest_sha256"]:
            raise EvidenceError("stored record identity or digest differs from index")
        if scope and self._scope(manifest) != scope:
            raise EvidenceError("stored record workflow differs from archive scope")
        return manifest, contents

    def _legacy_migration(self, parent, index):
        """Move validated flat records without rewriting their contents."""
        payloads, removals = {}, []
        if not self.scopes:
            return payloads, removals
        for key, old in list(index["runs"].items()):
            if _entry_scope(old["path"], key):
                continue
            manifest, contents = self.read_record(parent, key, old)
            paths = [f"{old['path']}/{name}" for name in contents]
            flat = {**old, "path": "runs/" + old["path"].split("/")[-1]}
            if manifest.get("publication_profile") != "github-observed-metadata-only":
                raise EvidenceError("legacy record is not public metadata")
            entry = self._scoped_entry(manifest, flat)
            if self._git("ls-tree", "-r", "--name-only", parent, "--", entry["path"]):
                raise EvidenceError("legacy migration destination already exists")
            index["runs"][key] = entry
            payloads.update({f"{entry['path']}/{name}": data for name, data in contents.items()})
            removals.extend(paths)
        return payloads, removals

    def append(self, folder, *, retries=3):
        identity, manifest, entry, contents = load_candidate(folder)
        if self.scopes and manifest.get("publication_profile") != "github-observed-metadata-only":
            raise EvidenceError("scoped archive accepts public metadata only")
        entry = self._scoped_entry(manifest, entry)
        if type(retries) is not int or not 1 <= retries <= 5:
            raise EvidenceError("invalid retry limit")
        for _ in range(retries):
            parent = self.head()
            index = self._index(parent, manifest["repository_id"])
            original = index["runs"].get(identity)
            payloads, removals = self._legacy_migration(parent, index)
            old = index["runs"].get(identity)
            if old is not None:
                if old != entry:
                    raise EvidenceError("finalized run identity conflicts; recovery receipt required")
                for path, data in contents.items():
                    if self._blob(parent, f"{original['path']}/{path}", _LIMIT) != data:
                        raise EvidenceError("stored record differs from finalized candidate")
                actual = self._git("ls-tree", "-r", "--name-only", parent, "--", original["path"])
                if set(actual.decode().splitlines()) != {f"{original['path']}/{p}" for p in contents}:
                    raise EvidenceError("stored record inventory differs")
                if not removals:
                    return {"status": "unchanged", "commit": parent, "path": old["path"]}
                status = "migrated"
            else:
                if parent and self._git("ls-tree", "-r", "--name-only", parent, "--", entry["path"]):
                    raise EvidenceError("unindexed archive path already exists")
                index["runs"][identity] = entry
                payloads.update({f"{entry['path']}/{path}": data for path, data in contents.items()})
                status = "appended"
            indexes = {"index.json": index}
            if self.scopes:
                indexes["scope-map.json"] = self.scopes
            indexes.update({f"{scope}/index.json": value
                            for scope, value in self._scope_indexes(index).items()})
            for path, value in indexes.items():
                data = _encoded(value)
                if len(data) > _INDEX_LIMIT:
                    raise EvidenceError("archive index exceeds pilot size limit")
                payloads[path] = data
            with tempfile.TemporaryDirectory(prefix="log-index-") as tmp:
                env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index"),
                       "GIT_AUTHOR_NAME": "CAD CI archive",
                       "GIT_AUTHOR_EMAIL": "archive@example.invalid",
                       "GIT_COMMITTER_NAME": "CAD CI archive",
                       "GIT_COMMITTER_EMAIL": "archive@example.invalid"}
                self._git("read-tree", parent or "--empty", env=env)
                if removals:
                    deletion_info = "".join(f"0 {_ZERO}\t{path}\n" for path in sorted(removals))
                    self._git("update-index", "--index-info", data=deletion_info.encode(), env=env)
                for path, data in sorted(payloads.items()):
                    blob = self._git("hash-object", "-w", "--stdin", data=data).decode().strip()
                    self._git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)
                tree = self._git("write-tree", env=env).decode().strip()
                parents = ("-p", parent) if parent else ()
                commit = self._git("commit-tree", tree, *parents, "-m",
                                   f"log: append {identity}", env=env).decode().strip()
            result = self._invoke("update-ref", _REF, commit, parent or _ZERO)
            if result.returncode == 0:
                return {"status": status, "commit": commit, "path": entry["path"]}
            if self.head() == parent:
                raise EvidenceError("archive ref update failed without concurrent change")
        raise EvidenceError("archive ref changed too often; bounded retry exhausted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--record", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(LocalArchive(args.archive).append(args.record), sort_keys=True))


if __name__ == "__main__":
    main()
