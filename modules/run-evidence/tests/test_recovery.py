"""Exercise recovery using an isolated bare Git archive; no remote writes."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.health import health_report
from cad_reference_run_evidence.recovery import recover_local
from cad_reference_run_evidence.record import EvidenceError
from test_record import REPO, SHA, attempt


SCOPES = (".github/workflows/ci.yml=_local_root",
          ".github/workflows/scenario.yml=fixtures/minimal")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        remote = Path(temp.name) / "archive.git"
        subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
        self.archive = LocalArchive(remote, scopes=SCOPES)
        self.client = Mock()
        self.runs = {
            (123, 1): attempt(conclusion="failure"),
            (123, 2): attempt(run_attempt=2, conclusion="success"),
            (124, 1): attempt(id=124, path=".github/workflows/scenario.yml",
                              conclusion="cancelled"),
        }
        self.client.json.side_effect = lambda path: self.runs[
            (123, 2) if path.endswith("/123") else (124, 1)]
        self.client.attempt.side_effect = lambda run, number: self.runs[run, number]
        self.client.jobs.return_value = []

    def recover(self):
        return recover_local(self.archive, self.client, REPO, 42, [123, 124], SHA)

    def test_exact_attempts_and_repeat_no_writes(self):
        result = self.recover()
        self.assertEqual("completed", result["status"])
        self.assertEqual(3, result["planned_attempts"])
        self.assertEqual([(123, 1), (123, 2), (124, 1)],
                         [(r["run_id"], r["attempt"]) for r in result["appended"]])
        self.assertTrue(result["appended"][-1]["path"].startswith("fixtures/minimal/"))
        first = result["final_commit"]
        self.assertEqual(first, self.archive.head())
        self.client.jobs.reset_mock()
        repeat = self.recover()
        self.assertEqual([], repeat["appended"])
        self.assertEqual(first, repeat["final_commit"])
        self.client.jobs.assert_not_called()
        report = health_report(self.archive, self.client, REPO, 42, [123, 124])
        self.assertTrue(report["archive_integrity"])
        self.assertEqual(["present"] * 3, [row["status"] for row in report["attempts"]])

    def test_incomplete_collection_prevents_all_writes(self):
        self.client.jobs.side_effect = [[], EvidenceError("unavailable"), []]
        with self.assertRaisesRegex(EvidenceError, "inventory is incomplete"):
            self.recover()
        self.assertIsNone(self.archive.head())

    def test_source_change_after_planning_prevents_all_writes(self):
        self.client.attempt.side_effect = [
            self.runs[123, 1], self.runs[123, 2], self.runs[124, 1],
            attempt(conclusion="success")]
        with self.assertRaisesRegex(EvidenceError, "attempt changed"):
            self.recover()
        self.assertIsNone(self.archive.head())

    def test_partial_append_failure_is_explicit(self):
        original = self.archive.append
        calls = 0

        def append(folder):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise EvidenceError("ref moved")
            return original(folder)

        with patch.object(self.archive, "append", side_effect=append):
            result = self.recover()
        self.assertEqual("failed", result["status"])
        self.assertEqual({"run_id": 123, "attempt": 2}, result["failed_attempt"])
        self.assertEqual(1, len(result["appended"]))
        self.assertEqual(result["appended"][0]["commit"], self.archive.head())
        retry = self.recover()
        self.assertEqual("completed", retry["status"])
        self.assertEqual(2, len(retry["appended"]))

    def test_unavailable_source_blocks_recovery(self):
        self.client.json.side_effect = EvidenceError("unavailable")
        with self.assertRaisesRegex(EvidenceError, "health check blocks"):
            self.recover()
        self.assertIsNone(self.archive.head())
