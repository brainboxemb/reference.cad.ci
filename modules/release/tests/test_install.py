"""Installation tests: exact bytes, local ownership and preflight failure."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from cad_reference_release.install import STATE, install
from cad_reference_release.snapshot import SnapshotError, assemble


class InstallTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.consumer = self.root / "consumer"
        self.consumer.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.paths = ["modules/a.py", "modules/b.py"]
        (self.source / "modules").mkdir()
        for path in self.paths:
            (self.source / path).write_text("value = 1\n", encoding="utf-8")
        (self.source / "local.md").write_text("Reference documentation\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "Initial")
        (self.consumer / "local.md").write_text("Consumer owned\n", encoding="utf-8")
        self.first = self.archive("1.0.0")

    def test_preview_copy_and_idempotence(self):
        expected = (*self.paths, STATE)
        self.assertEqual(expected, install(self.first, self.consumer, "1.0.0",
                                          self.paths, check_only=True))
        self.assertFalse((self.consumer / "modules").exists())
        self.assertEqual(expected, install(self.first, self.consumer, "1.0.0", self.paths))
        with ZipFile(self.first) as z:
            for path in self.paths:
                self.assertEqual(z.read(path), (self.consumer / path).read_bytes())
        self.assertEqual("Consumer owned\n", (self.consumer / "local.md").read_text())
        self.assertEqual((), install(self.first, self.consumer, "1.0.0", self.paths))

    def test_upgrade_and_rollback(self):
        install(self.first, self.consumer, "1.0.0", self.paths)
        second = self.next_archive()
        self.assertEqual((*self.paths, STATE), install(second, self.consumer, "1.0.1", self.paths))
        self.assertIn(b"value = 2", (self.consumer / self.paths[0]).read_bytes())
        install(self.first, self.consumer, "1.0.0", self.paths)
        self.assertIn(b"value = 1", (self.consumer / self.paths[0]).read_bytes())

    def test_drift_preflight_keeps_other_files_and_state(self):
        install(self.first, self.consumer, "1.0.0", self.paths)
        second = self.next_archive()
        first_bytes = (self.consumer / self.paths[0]).read_bytes()
        state = (self.consumer / STATE).read_bytes()
        (self.consumer / self.paths[1]).write_text("local edit\n")
        with self.assertRaisesRegex(SnapshotError, "local modification"):
            install(second, self.consumer, "1.0.1", self.paths)
        self.assertEqual(first_bytes, (self.consumer / self.paths[0]).read_bytes())
        self.assertEqual(state, (self.consumer / STATE).read_bytes())

    def test_unowned_destination_not_overwritten(self):
        with self.assertRaisesRegex(SnapshotError, "unowned"):
            install(self.first, self.consumer, "1.0.0", ["local.md"])
        self.assertFalse((self.consumer / STATE).exists())

    def test_selection_change_rejected(self):
        install(self.first, self.consumer, "1.0.0", self.paths)
        with self.assertRaisesRegex(SnapshotError, "selection changed"):
            install(self.first, self.consumer, "1.0.0", self.paths[:1])

    def test_wrong_version_and_unknown_selection_no_writes(self):
        for version, selection in (("9.0.0", self.paths), ("1.0.0", ["missing.py"])):
            with self.assertRaises(SnapshotError):
                install(self.first, self.consumer, version, selection)
        self.assertFalse((self.consumer / "modules").exists())

    def test_symlink_parent_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (self.consumer / "modules").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaisesRegex(SnapshotError, "symlink"):
            install(self.first, self.consumer, "1.0.0", self.paths)
        self.assertEqual([], list(outside.iterdir()))

    def test_missing_owned_file_requires_review(self):
        install(self.first, self.consumer, "1.0.0", self.paths)
        (self.consumer / self.paths[1]).unlink()
        with self.assertRaisesRegex(SnapshotError, "missing"):
            install(self.first, self.consumer, "1.0.0", self.paths)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.source), *args], text=True)

    def archive(self, version):
        sha = self.git("rev-parse", "HEAD").strip()
        output = self.root / f"{version}.zip"
        assemble(self.source, sha, version, self.paths + ["local.md"], output)
        return output

    def next_archive(self):
        (self.source / self.paths[0]).write_text("value = 2\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "Update")
        return self.archive("1.0.1")
