"""Verify per-scope performance summaries using actual local archive commits."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.publish import public_record
from cad_reference_run_evidence.record import EvidenceError, write_candidate
from cad_reference_run_evidence.scope_report import markdown, scope_report
from test_health import SCOPES
from test_record import REPO, SHA, attempt, job


class ScopeReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        repo = self.root / "archive.git"
        subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
        self.archive = LocalArchive(repo, scopes=SCOPES)

    def store(self, run_id, *, duration, complete=True, ref=None, **changes):
        run = attempt(id=run_id, **changes)
        end = f"2026-12-10T13:51:{36 + duration:02d}Z"
        jobs = [job(900 + run_id, "2026-12-10T13:51:36Z", end,
                    run_id=run_id, run_attempt=run["run_attempt"])]
        records = public_record(REPO, run_id, run["run_attempt"], run, jobs,
                                jobs_complete=complete)
        if ref is not None:
            records["manifest.json"]["diagnostic_artifact"] = {"availability": ref}
        self.archive.append(write_candidate(self.root / f"staging-{run_id}", records, SHA))

    def test_scopes_contexts_outcomes_and_missing_samples(self):
        self.store(123, duration=10, ref="available")
        self.store(124, duration=20, complete=False, ref="unavailable")
        self.store(125, duration=5, conclusion="failure")
        self.store(126, duration=3, event="push", head_branch="main")
        self.store(127, duration=2, path=".github/workflows/scenario.yml",
                   event="push", ref="expired", run_attempt=2)
        head = self.archive.head()
        report = scope_report(self.archive, REPO, 42)
        self.assertEqual(head, report["archive_commit"])
        self.assertEqual(head, self.archive.head())
        self.assertEqual(5, report["archive_records"])
        local = report["scopes"]["_local_root"]
        self.assertEqual(4, local["attempts"])
        self.assertEqual({"failure": 1, "success": 3}, local["conclusions"])
        self.assertEqual({"available": 1, "not-recorded": 2, "unavailable": 1},
                         local["reference_availability_at_collection"])
        groups = {(g["context"], g["conclusion"]): g for g in local["groups"]}
        success = groups["pr", "success"]
        self.assertEqual(2, success["attempts"])
        self.assertEqual({"samples": 1, "missing": 1, "min": 10, "median": 10, "max": 10},
                         success["metrics"]["job_elapsed_sum_seconds"])
        self.assertEqual(5, groups["pr", "failure"]["metrics"]["job_elapsed_sum_seconds"]["median"])
        self.assertEqual(3, groups["main", "success"]["metrics"]["job_elapsed_sum_seconds"]["median"])
        fixture = report["scopes"]["fixtures/minimal"]
        self.assertEqual(1, fixture["attempts"])
        metrics = fixture["groups"][0]["metrics"]
        self.assertEqual(2, metrics["job_elapsed_sum_seconds"]["median"])
        self.assertEqual(0, metrics["run_queue_seconds"]["samples"])
        self.assertEqual(1, metrics["run_queue_seconds"]["missing"])
        self.assertEqual({"expired": 1}, fixture["reference_availability_at_collection"])
        rendered = markdown(report)
        self.assertIn("## _local_root", rendered)
        self.assertIn("## fixtures/minimal", rendered)
        self.assertIn("10 [10–10] (1/2)", rendered)
        self.assertIn("Job sums are not wall time", rendered)

    def test_empty_archive_and_invalid_timing(self):
        report = scope_report(self.archive, REPO, 42)
        self.assertEqual(0, report["archive_records"])
        self.assertEqual([], report["scopes"]["_local_root"]["groups"])
        run = attempt()
        records = public_record(REPO, 123, 1, run, [])
        records["timing.json"]["wall_seconds"] = -1
        self.archive.append(write_candidate(self.root / "invalid", records, SHA))
        with self.assertRaisesRegex(EvidenceError, "timing measurement"):
            scope_report(self.archive, REPO, 42)
