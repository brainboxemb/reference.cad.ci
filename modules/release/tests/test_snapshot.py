"""Independent expected bytes and archive failure cases."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from cad_reference_release.snapshot import (
    MANIFEST, SnapshotError, assemble, stamp, verify,
)


class HeaderTests(unittest.TestCase):
    def test_python_shebang_and_encoding_are_preserved(self):
        raw = b"#!/usr/bin/env python3\n# coding: utf-8\nprint('ok')\n"
        data, stamped = stamp("a.py", raw, "1.2.3")
        self.assertTrue(stamped)
        self.assertEqual(raw.splitlines()[:2], data.splitlines()[:2])
        self.assertIn(b"Reference-Version: 1.2.3", data.splitlines()[2])
        compile(data, "a.py", "exec")

    def test_markdown_front_matter_stays_first(self):
        for delimiter in (b"---", b"+++"):
            raw = delimiter + b"\ntitle: example\n" + delimiter + b"\n# Heading\n"
            data, stamped = stamp("site/content/page.md", raw, "1.2.3")
            self.assertTrue(stamped)
            self.assertEqual(raw.splitlines()[:3], data.splitlines()[:3])
            self.assertTrue(data.splitlines()[3].startswith(b"<!-- Reference:"))
            self.assertTrue(data.endswith(b"# Heading\n"))

    def test_css_charset_stays_first(self):
        raw = b'@charset "UTF-8";\nbody { color: red; }\n'
        data, stamped = stamp("style.css", raw, "1.2.3")
        self.assertTrue(stamped)
        self.assertEqual(raw.splitlines()[0], data.splitlines()[0])
        self.assertTrue(data.splitlines()[1].startswith(b"/* Reference:"))

    def test_binary_and_strict_json_unchanged(self):
        for path, raw in (("x.png", b"\x89PNG\x00"), ("x.json", b'{"a":1}')):
            self.assertEqual((raw, False), stamp(path, raw, "1.2.3"))

    def test_bom_and_crlf(self):
        raw = b"\xef\xbb\xbfkey: value\r\n"
        data, stamped = stamp("ci.yml", raw, "1.2.3")
        self.assertTrue(stamped)
        self.assertTrue(data.startswith(b"\xef\xbb\xbf# Reference:"))
        self.assertTrue(data.endswith(b"\r\nkey: value\r\n"))

    def test_unterminated_front_matter_rejected(self):
        with self.assertRaises(SnapshotError):
            stamp("SKILL.md", b"---\nname: broken\n", "1.2.3")

    def test_json_front_matter_preserved(self):
        raw = b'{"title":"Test"}\nBody\n'
        self.assertEqual((raw, False), stamp("index.md", raw, "1.2.3"))

    def test_invalid_version_rejected(self):
        for value in ("latest", "v1.2.3", "01.2.3", "1.2", "1.2.3\n"):
            with self.subTest(value=value), self.assertRaises(SnapshotError):
                stamp("a.py", b"", value)


class SnapshotTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "source"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Snapshot fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.repo / "tool.py").write_bytes(b"print('committed')\n")
        (self.repo / "config.json").write_bytes(b'{"value":1}\n')
        (self.repo / "local.md").write_text("Not distributed\n", encoding="utf-8")
        self.git("add", ".")
        self.git("update-index", "--chmod=+x", "tool.py")
        self.git("commit", "-qm", "Fixture")
        self.sha = self.git("rev-parse", "HEAD").strip()
        self.selected = ["tool.py", "config.json"]

    def test_consumer_workflow_is_relocated_not_local_workflow(self):
        for name, body in (("workflows/ci.yml", "name: Consumer\n"),
                           (".github/workflows/ci.yml", "name: Local\n"),
                           ("_local_root/ci.yml", "schema: 1\n")):
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body)
        self.git("add", ".")
        self.git("commit", "-qm", "Workflow fixtures")
        self.sha = self.git("rev-parse", "HEAD").strip()
        archive, manifest = self.build(paths={".github/workflows/ci.yml": "workflows/ci.yml"})
        self.assertEqual([".github/workflows/ci.yml"], [r["path"] for r in manifest["files"]])
        with ZipFile(archive) as z:
            self.assertIn(b"name: Consumer", z.read(".github/workflows/ci.yml"))
            self.assertNotIn(b"name: Local", z.read(".github/workflows/ci.yml"))
        for selection in ([".github/workflows/ci.yml"], ["_local_root/ci.yml"],
                          ["workflows/ci.yml"], {"tool.py": "workflows/ci.yml"}):
            with self.subTest(selection=selection), self.assertRaises(SnapshotError):
                self.build("forbidden.zip", selection)

    def test_exact_commit_and_selection(self):
        (self.repo / "tool.py").write_bytes(b"print('dirty')\n")
        archive, manifest = self.build()
        self.assertEqual(self.sha, manifest["source_sha"])
        self.assertEqual(["config.json", "tool.py"], [row["path"] for row in manifest["files"]])
        self.assertEqual("100755", manifest["files"][1]["mode"])
        with ZipFile(archive) as z:
            self.assertEqual({MANIFEST, *self.selected}, set(z.namelist()))
            self.assertIn(b"committed", z.read("tool.py"))
            self.assertNotIn(b"dirty", z.read("tool.py"))
            self.assertEqual(b'{"value":1}\n', z.read("config.json"))
        self.assertEqual(manifest, verify(archive, version="1.2.3", source_sha=self.sha))

    def test_deterministic_order_and_immutable_output(self):
        first, _ = self.build()
        second, _ = self.build("other.zip", list(reversed(self.selected)))
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with self.assertRaises(FileExistsError):
            self.build()

    def test_missing_duplicate_and_unsafe_paths(self):
        for paths in (["missing.py"], ["tool.py", "tool.py"], ["tool.py", "TOOL.py"],
                      ["../tool.py"], ["/tool.py"], [".git/config"], ["nested/.git/config"], ["CON.txt"],
                      ["config.json", "config.json/child"], [MANIFEST]):
            with self.subTest(paths=paths), self.assertRaises(SnapshotError):
                self.build(paths=paths)

    def test_symlink_is_not_a_distributable_regular_file(self):
        # Create a Git symlink entry without needing OS symlink privileges.
        oid = self.git("rev-parse", "HEAD:tool.py").strip()
        self.git("update-index", "--add", "--cacheinfo", f"120000,{oid},link")
        self.git("commit", "-qm", "Add symlink")
        self.sha = self.git("rev-parse", "HEAD").strip()
        with self.assertRaises(SnapshotError):
            self.build(paths=["link"])

    def test_wrong_version_and_source_rejected(self):
        archive, _ = self.build()
        with self.assertRaises(SnapshotError):
            verify(archive, version="1.2.4")
        with self.assertRaises(SnapshotError):
            verify(archive, version="1.2.3", source_sha="a" * 40)

    def test_tampered_bytes_rejected(self):
        archive, _ = self.build()
        bad = self.rewrite(archive, "tampered.zip",
                           lambda path, data: data.replace(b"committed", b"malicious")
                           if path == "tool.py" else data)
        with self.assertRaisesRegex(SnapshotError, "hash mismatch"):
            verify(bad, version="1.2.3")

    def test_unlisted_member_rejected(self):
        archive, _ = self.build()
        bad = self.rewrite(archive, "extra.zip", lambda _, data: data,
                           [("../escape", b"not allowed")])
        with self.assertRaises(SnapshotError):
            verify(bad, version="1.2.3")

    def test_manifest_path_traversal_rejected(self):
        archive, _ = self.build()
        def tamper(path, data):
            if path != MANIFEST:
                return data
            doc = json.loads(data)
            doc["files"][0]["path"] = "../escape"
            return json.dumps(doc).encode()
        bad = self.rewrite(archive, "badmanifest.zip", tamper)
        with self.assertRaises(SnapshotError):
            verify(bad, version="1.2.3")

    def test_duplicate_manifest_key_rejected(self):
        archive, _ = self.build()
        bad = self.rewrite(archive, "duplicate.zip",
                           lambda path, data: data.replace(b'"schema": 1,', b'"schema": 1, "schema": 1,')
                           if path == MANIFEST else data)
        with self.assertRaisesRegex(SnapshotError, "duplicate manifest key"):
            verify(bad, version="1.2.3")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True)

    def build(self, name="snapshot.zip", paths=None):
        output = self.root / name
        manifest = assemble(self.repo, self.sha, "1.2.3",
                            self.selected if paths is None else paths, output)
        return output, manifest

    def rewrite(self, source, name, transform, extras=()):
        target = self.root / name
        with ZipFile(source) as before, ZipFile(target, "x") as after:
            for info in before.infolist():
                after.writestr(info, transform(info.filename, before.read(info)))
            for path, data in extras:
                after.writestr(path, data)
        return target


if __name__ == "__main__":
    unittest.main()
