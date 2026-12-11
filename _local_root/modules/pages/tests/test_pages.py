"""Reference-local documentation and publication checks without network writes."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "_local_root/modules/pages/src" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pages = load("pages")
publisher = load("publish_pages")


class PagesTests(unittest.TestCase):
    def test_local_workflow_is_independent_and_pr_read_only(self):
        import yaml
        ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
        workflow = yaml.safe_load((ROOT / ".github/workflows/pages.yml").read_text())
        self.assertNotIn("pages", ci["jobs"])
        self.assertNotIn("needs", workflow["jobs"]["build"])
        self.assertEqual({"contents": "read"}, workflow["permissions"])
        self.assertNotIn("permissions", workflow["jobs"]["build"])
        self.assertEqual({"build", "publish"}, set(workflow["jobs"]))
        publish = workflow["jobs"]["publish"]
        self.assertIn("github.event_name != 'pull_request'", publish["if"])
        self.assertIn("github.ref == 'refs/heads/main'", publish["if"])
        self.assertEqual("build", publish["needs"])
        self.assertEqual({"contents": "write"}, publish["permissions"])
        actions = [step.get("uses", "") for job in workflow["jobs"].values()
                   for step in job["steps"]]
        self.assertFalse(any("deploy-pages" in action or "upload-pages-artifact" in action
                             for action in actions))
        self.assertTrue(any("upload-artifact" in action for action in actions))
        self.assertTrue(any("download-artifact" in action for action in actions))

    def test_projection_routes_and_source_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            git(root, "init", "-q")
            for name, body in {
                "docs/README.md": "# Guide\n[Architecture](dhf/architecture/README.md)\n",
                "docs/dhf/architecture/README.md": "# Design\n[CI](ci.md#flow)\n[Config](../../../ci.yml)\n",
                "docs/dhf/architecture/ci.md": "# CI\n## Flow\n",
                "ci.yml": "schema: 1\n",
            }.items():
                file = root / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(body)
            git(root, "add", ".")
            site = Path(tmp) / "site"
            sha = "a" * 40
            routes = pages.project(root, site, sha, "https://example.invalid/reference/")
            self.assertEqual("docs/architecture/", routes["docs/dhf/architecture/README.md"])
            design = (site / "content/docs/architecture/_index.md").read_text()
            self.assertIn("/reference/docs/architecture/ci/#flow", design)
            self.assertIn(f"/blob/{sha}/ci.yml", design)
            self.assertIn("/reference/docs/architecture/", (site / "content/docs/_index.md").read_text())

    def test_missing_rendered_link_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for route in ("", "docs/", "examples/", "verification/"):
                path = root / route / "index.html"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("<html></html>")
            (root / "index.html").write_text('<a href="/reference/missing/">Missing</a>')
            with self.assertRaisesRegex(ValueError, "missing local website links"):
                pages.verify(root, {}, "https://example.invalid/reference/")


class PublicationTests(unittest.TestCase):
    def test_initial_publish_repeat_stale_and_modified_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote = root / "remote.git"
            remote.mkdir()
            git(remote, "init", "--bare", "-q")
            repo = root / "source"
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            git(repo, "config", "user.name", "Fixture")
            git(repo, "config", "user.email", "fixture@example.invalid")
            (repo / "README.md").write_text("Reference\n")
            git(repo, "add", ".")
            git(repo, "commit", "-qm", "Initial")
            git(repo, "remote", "add", "origin", str(remote))
            git(repo, "push", "-q", "origin", "main")
            sha = git(repo, "rev-parse", "HEAD")
            site = root / "site"
            site.mkdir()
            data = b"<html>Reference</html>"
            (site / "index.html").write_bytes(data)
            (site / ".nojekyll").write_bytes(b"")
            manifest = {
                "schema": 1, "kind": "reference-pages",
                "repository": "brainboxemb/reference.cad.ci", "scope": "main",
                "mode": "main", "source_sha": sha,
                "files": [{"path": name, "size": len(value), "sha256": hashlib.sha256(value).hexdigest()}
                          for name, value in (("index.html", data), (".nojekyll", b""))],
            }
            (site / "pages-manifest.json").write_text(json.dumps(manifest))
            publisher.publish(repo, site, sha)
            first = git(remote, "rev-parse", "refs/heads/gh-pages")
            self.assertEqual("<html>Reference</html>", git(remote, "show", "gh-pages:index.html"))
            self.assertEqual(sha, git(remote, "rev-parse", "refs/heads/main"))
            publisher.publish(repo, site, sha)
            self.assertEqual(first, git(remote, "rev-parse", "refs/heads/gh-pages"))
            (site / "index.html").write_text("modified")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                publisher.publish(repo, site, sha)
            (site / "index.html").write_bytes(data)
            git(repo, "commit", "--allow-empty", "-qm", "Advance source")
            git(repo, "push", "-q", "origin", "main")
            with self.assertRaisesRegex(ValueError, "MAIN changed"):
                publisher.publish(repo, site, sha)
            self.assertEqual(first, git(remote, "rev-parse", "refs/heads/gh-pages"))


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], text=True,
                                   stderr=subprocess.STDOUT).strip()
