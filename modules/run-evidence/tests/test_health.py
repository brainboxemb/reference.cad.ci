"""Read-only health checks using real isolated Git storage and observed API fixtures."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.health import health_report
from cad_reference_run_evidence.publish import public_record
from cad_reference_run_evidence.record import EvidenceError, write_candidate
from test_record import REPO, SHA, attempt


SCOPES = (".github/workflows/ci.yml=_local_root",
          ".github/workflows/scenario.yml=fixtures/minimal")


class HealthTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        remote = self.root / "archive.git"
        subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
        self.archive = LocalArchive(remote, scopes=SCOPES)
        self.client = Mock()

    def store(self, run_id=123, **changes):
        run = attempt(id=run_id, **changes)
        records = public_record(REPO, run_id, run["run_attempt"], run, [])
        return self.archive.append(write_candidate(
            self.root / f"staging-{run_id}", records, SHA))

    def test_present_missing_retry_cancelled_and_pending(self):
        old = self.store()
        latest = {123: attempt(run_attempt=2), 124: attempt(id=124, status="in_progress")}
        observed = {(123, 1): attempt(pull_requests=[]),
                    (123, 2): attempt(run_attempt=2, conclusion="cancelled"),
                    (124, 1): latest[124]}
        self.client.json.side_effect = lambda path: latest[int(path.split("/")[-1])]
        self.client.attempt.side_effect = lambda run, number: observed[run, number]
        result = health_report(self.archive, self.client, REPO, 42, [123, 124])
        self.assertTrue(result["archive_integrity"])
        self.assertEqual(["present", "missing", "pending"],
                         [r["status"] for r in result["attempts"]])
        self.assertEqual([{"run_id": 123, "attempt": 2, "scope": "_local_root"}],
                         result["recovery_plan"])
        self.assertEqual(old["commit"], self.archive.head())
        self.client.jobs.assert_not_called()

    def test_conflict_and_unavailable_block_recovery(self):
        self.store()
        self.client.json.side_effect = [attempt(run_attempt=2), EvidenceError("unavailable")]
        self.client.attempt.side_effect = [
            attempt(conclusion="failure"), attempt(run_attempt=2)]
        result = health_report(self.archive, self.client, REPO, 42, [123, 124])
        self.assertEqual(["conflict", "missing", "unavailable"],
                         [r["status"] for r in result["attempts"]])
        self.assertTrue(result["recovery_blocked"])
        self.assertEqual([], result["recovery_plan"])

    def test_scope_and_bounds(self):
        self.client.json.return_value = attempt(path=".github/workflows/pages.yml")
        self.client.attempt.return_value = self.client.json.return_value
        result = health_report(self.archive, self.client, REPO, 42, [123])
        self.assertEqual("ineligible", result["attempts"][0]["status"])
        self.assertEqual([], result["recovery_plan"])
        with self.assertRaises(EvidenceError):
            health_report(self.archive, self.client, REPO, 42, [123, 123])

    def test_corrupt_record_blocks_recovery(self):
        result = self.store()
        # Change only a stored file in a disposable archive, leaving the index
        # and manifest intact. No production ref is touched.
        self.archive._blob = Mock(wraps=self.archive._blob)
        original = self.archive._blob._mock_wraps
        self.archive._blob.side_effect = lambda commit, path, limit: (
            b"corrupted" if path.endswith("/summary.md") else original(commit, path, limit))
        self.client.json.return_value = attempt()
        self.client.attempt.return_value = attempt()
        report = health_report(self.archive, self.client, REPO, 42, [123])
        self.assertFalse(report["archive_integrity"])
        self.assertEqual(["42/123/1"], report["invalid_records"])
        self.assertTrue(report["recovery_blocked"])
        self.assertEqual(result["commit"], self.archive.head())
