"""Phase reporting never writes or downloads an unbound diagnostic artifact."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.artifact_reference import artifact_reference
from cad_reference_run_evidence.phase_report import phase_report, validate_acceptance_timing
from cad_reference_run_evidence.publish import public_record
from cad_reference_run_evidence.record import EvidenceError, write_candidate
from test_artifact_reference import artifact
from test_health import SCOPES
from test_job_results import zipped
from test_record import REPO, SHA, attempt


NAMES = ("reference-selection", "snapshot-installation", "multi-root-and-projects",
         "scenario-verification", "scenario-suite", "run-evidence", "integrated-snapshot")


def timing():
    return {"schema": 1, "source_sha": SHA, "reference_sha": "b" * 40,
            "elapsed_seconds": 9.0,
            "stages": [{"name": name, "status": "passed", "elapsed_seconds": 1.0}
                       for name in NAMES]}


class PhaseReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        repo = self.root / "archive.git"
        subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
        self.archive = LocalArchive(repo, scopes=SCOPES)
        self.run = attempt()
        self.raw = zipped({"acceptance-timing.json": timing()})
        self.artifact = artifact(self.run, digest="sha256:" + hashlib.sha256(self.raw).hexdigest(),
                                 size_in_bytes=len(self.raw))
        self.client = Mock()
        self.client.attempt.return_value = self.run
        self.client.artifacts.return_value = [self.artifact]
        self.client.download_receipt.return_value = self.raw

    def store(self, *, reference=True):
        records = public_record(REPO, 123, 1, self.run, [])
        if reference:
            records["manifest.json"]["diagnostic_artifact"] = artifact_reference(
                self.run, [self.artifact])
        return self.archive.append(write_candidate(self.root / "stage", records, SHA))["commit"]

    def report(self):
        return phase_report(self.archive, self.client, REPO, 42, 123, 1)

    def test_exact_reference_and_read_only_timing(self):
        head = self.store()
        result = self.report()
        self.assertEqual("producer-reported", result["availability"])
        self.assertEqual("_local_root", result["scope"])
        self.assertEqual(27.0, result["observed_timing"]["wall_proxy_seconds"])
        self.assertEqual(9.0, result["producer_timing"]["elapsed_seconds"])
        self.assertEqual("producer-reported-not-independent-verification",
                         result["producer_timing"]["trust"])
        self.assertEqual(head, self.archive.head())
        self.client.artifacts.assert_called_once_with(self.run)
        self.client.download_receipt.assert_called_once_with(self.artifact)
        self.client.jobs.assert_not_called()

    def test_legacy_record_does_not_query_api(self):
        self.store(reference=False)
        self.assertEqual("not-recorded", self.report()["availability"])
        self.client.attempt.assert_not_called()
        self.client.download_receipt.assert_not_called()

    def test_expired_missing_and_changed_reference_never_downloaded(self):
        head = self.store()
        for inventory, expected in (([], "missing"),
                                    ([{**self.artifact, "expired": True}], "expired"),
                                    ([{**self.artifact, "id": 790}], "conflict"),
                                    ([{**self.artifact, "digest": "sha256:" + "d" * 64}], "conflict")):
            self.client.artifacts.return_value = inventory
            with self.subTest(expected=expected):
                result = self.report()
                self.assertEqual(expected, result["availability"])
                self.assertIsNone(result["producer_timing"])
        self.client.download_receipt.assert_not_called()
        self.assertEqual(head, self.archive.head())

    def test_wrong_bytes_do_not_become_producer_timing(self):
        self.store()
        self.client.download_receipt.return_value = b"wrong bytes"
        result = self.report()
        self.assertEqual("rejected-or-unavailable", result["availability"])
        self.assertIsNone(result["producer_timing"])

    def test_invalid_acceptance_schema_source_and_duration(self):
        bad = [
            {**timing(), "source_sha": "b" * 40},
            {**timing(), "elapsed_seconds": 1.0},
            {**timing(), "stages": [{"name": "arbitrary", "status": "passed",
                                     "elapsed_seconds": 1.0}] * 7},
            {**timing(), "elapsed_seconds": float("inf")},
        ]
        for row in bad:
            raw = zipped({"acceptance-timing.json": row})
            ref = {**self.artifact, "digest": "sha256:" + hashlib.sha256(raw).hexdigest()}
            with self.assertRaises(EvidenceError):
                validate_acceptance_timing(raw, ref, self.run)
