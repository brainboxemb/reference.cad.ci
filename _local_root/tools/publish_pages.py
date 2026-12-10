"""Publish verified MAIN documentation to gh-pages with a normal Git push.

Adapted from the existing SCPF Pages publisher. Reference-local, single-scope
only; refuse unknown existing generated trees and stale source revisions.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), *args],
                          check=check, capture_output=True, text=True)


def remote_sha(repo, branch):
    lines = git(repo, "ls-remote", "--heads", "origin", f"refs/heads/{branch}").stdout.splitlines()
    return lines[0].split()[0] if lines else None


def require_fresh(repo, sha):
    if git(repo, "rev-parse", "HEAD").stdout.strip() != sha or remote_sha(repo, "main") != sha:
        raise ValueError("MAIN changed; reject stale Pages build")


def publish(repo, site, sha):
    repo, site = repo.resolve(), site.resolve()
    manifest = json.loads((site / "pages-manifest.json").read_text())
    if (manifest["schema"] != 1 or manifest["kind"] != "reference-pages"
            or manifest["repository"] != "brainboxemb/reference.cad.ci"
            or manifest["scope"] != "main" or manifest["mode"] != "main"
            or manifest["source_sha"] != sha):
        raise ValueError("wrong Pages artifact identity")
    actual = {p.relative_to(site).as_posix(): p for p in site.rglob("*")
              if p.is_file() and p.name != "pages-manifest.json"}
    if any(p.is_symlink() for p in site.rglob("*")):
        raise ValueError("unexpected symlink")
    rows = {r["path"]: r for r in manifest["files"]}
    if set(actual) != set(rows):
        raise ValueError("Pages artifact inventory mismatch")
    for path, file in actual.items():
        if file.stat().st_size != rows[path]["size"] or hashlib.sha256(file.read_bytes()).hexdigest() != rows[path]["sha256"]:
            raise ValueError(f"Pages artifact hash mismatch: {path}")
    require_fresh(repo, sha)
    old = remote_sha(repo, "gh-pages")
    with tempfile.TemporaryDirectory(prefix="reference-pages-publish-") as tmp:
        target = Path(tmp) / "site"
        if old:
            git(repo, "fetch", "--no-tags", "origin", "refs/heads/gh-pages")
            fetched = git(repo, "rev-parse", "FETCH_HEAD").stdout.strip()
            if fetched != old:
                raise ValueError("gh-pages changed before staging")
            git(repo, "worktree", "add", "--detach", str(target), old)
        else:
            git(repo, "worktree", "add", "--detach", str(target), "HEAD")
        try:
            if old:
                previous = target / "pages-manifest.json"
                if not previous.is_file():
                    raise ValueError("unrecognized existing gh-pages tree")
                metadata = json.loads(previous.read_text())
                if metadata.get("kind") != "reference-pages" or metadata.get("repository") != manifest["repository"] or metadata.get("scope") != "main":
                    raise ValueError("existing gh-pages tree has another owner")
            else:
                git(target, "switch", "--orphan", "reference-pages-initial")
            for child in tuple(target.iterdir()):
                if child.name == ".git":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
            for child in site.iterdir():
                if child.is_dir():
                    shutil.copytree(child, target / child.name)
                else:
                    shutil.copy2(child, target / child.name)
            git(target, "add", "-A")
            if git(target, "diff", "--cached", "--quiet", check=False).returncode == 0:
                require_fresh(repo, sha)
                print("Pages already current")
                return
            git(target, "-c", "user.name=github-actions[bot]", "-c",
                "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "commit", "-m", f"Pages: main {sha}")
            require_fresh(repo, sha)
            if remote_sha(repo, "gh-pages") != old:
                raise ValueError("gh-pages moved; reject stale publication")
            git(target, "push", "origin", "HEAD:refs/heads/gh-pages")
            print("Published gh-pages:", git(target, "rev-parse", "HEAD").stdout.strip())
        finally:
            git(repo, "worktree", "remove", "--force", str(target), check=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    publish(args.repo, args.site, args.sha)
