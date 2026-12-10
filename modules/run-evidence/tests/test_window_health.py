"""Verify closed-window discovery without treating a partial listing as complete."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.health import window_health_report
from cad_reference_run_evidence.record import EvidenceError
from test_health import SCOPES
from test_record import REPO, attempt


START = "2026-01-01T00:00:00Z"
END = "2026-01-02T00:00:00Z"


def row(**changes):
    return attempt(created_at=START, **changes)


class WindowHealthTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        remote = Path(temp.name) / "archive.git"
        subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
        self.archive = LocalArchive(remote, scopes=SCOPES)
        self.client = Mock()

    def report(self):
        return window_health_report(self.archive, self.client, REPO, 42, START, END)

    def test_paginated_window_includes_prior_attempt_of_active_rerun(self):
        active = row(run_attempt=2, status="in_progress", conclusion=None)
        excluded = [row(id=i, path=".github/workflows/log.yml") for i in range(200, 300)]

        def json(path):
            if path == "actions/runs/123":
                return active
            query = parse_qs(urlsplit(path).query)
            self.assertEqual([START + ".." + END], query["created"])
            self.assertNotIn("status", query)
            items = [active, *excluded]
            offset = (int(query["page"][0]) - 1) * 100
            return {"total_count": len(items), "workflow_runs": items[offset:offset+100]}

        self.client.json.side_effect = json
        self.client.attempt.side_effect = [row(conclusion="failure"), active]
        report = self.report()
        self.assertEqual("run-creation-window", report["coverage"])
        self.assertEqual(101, report["window"]["listed_runs"])
        self.assertEqual(100, report["window"]["excluded_runs"])
        self.assertEqual(["missing", "pending"], [r["status"] for r in report["attempts"]])
        self.assertEqual([{"run_id": 123, "attempt": 1, "scope": "_local_root"}],
                         report["recovery_plan"])
        self.assertIsNone(self.archive.head())

    def test_empty_window_still_inspects_archive(self):
        self.client.json.return_value = {"total_count": 0, "workflow_runs": []}
        report = self.report()
        self.assertTrue(report["archive_integrity"])
        self.assertEqual([], report["attempts"])
        self.assertEqual([], report["recovery_plan"])
        self.client.attempt.assert_not_called()

    def test_reject_duplicate_truncated_oversized_and_out_of_window(self):
        for inventory in (
                {"total_count": 2, "workflow_runs": [row(), row()]},
                {"total_count": 2, "workflow_runs": []},
                {"total_count": 501, "workflow_runs": []},
                {"total_count": 1, "workflow_runs": [attempt(created_at="2025-01-01T00:00:00Z")]},
                {"total_count": 51, "workflow_runs": [row(id=i) for i in range(1, 52)]}):
            self.client.json.return_value = inventory
            with self.subTest(inventory=inventory["total_count"]), self.assertRaises(EvidenceError):
                self.report()

    def test_inventory_change_blocks_result(self):
        self.client.json.side_effect = [
            {"total_count": 1, "workflow_runs": [row()]}, row(),
            {"total_count": 1, "workflow_runs": [row(run_attempt=2)]}]
        self.client.attempt.return_value = row()
        with self.assertRaisesRegex(EvidenceError, "inventory changed"):
            self.report()

    def test_stale_listing_detects_changed_attempt_count(self):
        inventory = {"total_count": 1, "workflow_runs": [row()]}
        self.client.json.side_effect = [inventory, row(run_attempt=2), inventory]
        self.client.attempt.side_effect = [row(), row(run_attempt=2)]
        with self.assertRaisesRegex(EvidenceError, "attempt inventory changed"):
            self.report()

    def test_invalid_window_bounds(self):
        for start, end in ((END, START), ("2025-01-01T00:00:00Z", END),
                           (START, "2099-01-01T00:00:00Z"), ("2026-1-01T00:00:00Z", END)):
            with self.subTest(start=start, end=end), self.assertRaises(EvidenceError):
                window_health_report(self.archive, self.client, REPO, 42, start, end)
        self.client.json.assert_not_called()
