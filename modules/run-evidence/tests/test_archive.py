"""Use real isolated bare Git repositories, never the consumer's refs."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.record import EvidenceError, normalize, write_candidate
from test_record import attempt, REPO, SHA, RAW


class ArchiveTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git_dir = self.root / "archive.git"
        subprocess.run(["git", "init", "--bare", "-q", str(self.git_dir)], check=True)
        self.archive = LocalArchive(self.git_dir)

    def test_append_rerun_and_exact_repeat(self):
        first = self.record()
        one = self.archive.append(first)
        self.assertEqual("appended", one["status"])
        duplicate = self.archive.append(first)
        self.assertEqual({"status": "unchanged", "commit": one["commit"], "path": one["path"]}, duplicate)
        second = self.record(number=2, run_started_at="2026-12-10T14:00:00Z",
                             updated_at="2026-12-10T14:00:13Z")
        two = self.archive.append(second)
        self.assertEqual("appended", two["status"])
        self.assertEqual((first / "manifest.json").read_bytes(),
                         self.read(two["commit"], one["path"] + "/manifest.json"))
        index = json.loads(self.read(two["commit"], "index.json"))
        self.assertEqual({"42/123/1", "42/123/2"}, set(index["runs"]))
        self.assertEqual(one["commit"], subprocess.check_output(
            ["git", "-C", str(self.git_dir), "rev-parse", two["commit"] + "^"], text=True).strip())

    def test_changed_display_name_or_bytes_cannot_replace_finalized_identity(self):
        first = self.record()
        result = self.archive.append(first)
        for changes in ({"updated_at": "2026-12-10T13:52:05Z"}, {"conclusion": "failure"}):
            with self.subTest(changes=changes), self.assertRaisesRegex(EvidenceError, "conflicts"):
                self.archive.append(self.record(**changes))
        self.assertEqual(result["commit"], self.archive.head())

    def test_tampered_or_extra_candidate_files_rejected_before_ref_write(self):
        first = self.record()
        (first / "summary.md").write_text("different bytes")
        with self.assertRaises(EvidenceError):
            self.archive.append(first)
        other = self.record(run_id=124)
        (other / "extra.txt").write_text("not in manifest")
        with self.assertRaises(EvidenceError):
            self.archive.append(other)
        self.assertIsNone(self.archive.head())

    def test_concurrent_append_retries_and_preserves_both_records(self):
        first, second = self.record(), self.record(run_id=124)
        original = self.archive._invoke
        raced = False
        def invoke(*args, **kwargs):
            nonlocal raced
            if args[0] == "update-ref" and not raced:
                raced = True
                LocalArchive(self.git_dir).append(second)
            return original(*args, **kwargs)
        with patch.object(self.archive, "_invoke", side_effect=invoke):
            result = self.archive.append(first)
        self.assertTrue(raced)
        index = json.loads(self.read(result["commit"], "index.json"))
        self.assertEqual({"42/123/1", "42/124/1"}, set(index["runs"]))
        self.assertEqual((second / "manifest.json").read_bytes(),
                         self.read(result["commit"], index["runs"]["42/124/1"]["path"] + "/manifest.json"))

    def test_reject_non_bare_repository(self):
        repo = self.root / "work"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        with self.assertRaisesRegex(EvidenceError, "bare"):
            LocalArchive(repo)

    def test_archive_rejects_another_repository(self):
        result = self.archive.append(self.record())
        different = self.record(run_id=124, repository={"id": 99, "full_name": REPO})
        with self.assertRaisesRegex(EvidenceError, "repository identity"):
            self.archive.append(different)
        self.assertEqual(result["commit"], self.archive.head())

    def record(self, run_id=123, number=1, **changes):
        run = attempt(id=run_id, run_attempt=number, **changes)
        records = normalize(REPO, run_id, number, run, [], raw_logs=RAW)
        return write_candidate(self.root / f"staging-{run_id}-{number}-{len(list(self.root.iterdir()))}",
                               records, SHA)

    def read(self, commit, path):
        return subprocess.check_output(["git", "-C", str(self.git_dir), "show", f"{commit}:{path}"])
