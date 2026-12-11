"""Independent expected run names, timestamps, identity and evidence files."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cad_reference_run_evidence.record import EvidenceError, normalize, write_candidate


REPO = "example/fixture"
SHA = "a" * 40
BASE = "b" * 40
RAW = {"observed": True, "retained": False, "size": 20, "sha256": "c" * 64}


class RecordTests(unittest.TestCase):

    def test_pr_name_and_exact_identity(self):
        record = self.record()
        manifest = record["manifest.json"]
        self.assertEqual("20261210T135136Z_0027s_pr_8_ci_123_a1", manifest["display_name"])
        self.assertEqual((42, 123, 1), tuple(manifest[k] for k in ("repository_id", "run_id", "attempt")))
        self.assertIsNone(manifest["base_ref"])
        self.assertIsNone(manifest["base_sha"])
        self.assertEqual("dev", manifest["pr_association"]["base_ref"])
        self.assertEqual(BASE, manifest["pr_association"]["base_sha"])
        self.assertTrue(manifest["pr_association"]["head_matches_attempt"])
        self.assertEqual("partial", manifest["completeness"])

    def test_permanent_context_and_workflow(self):
        for lane in ("main", "dev", "exp"):
            with self.subTest(lane=lane):
                m = self.record(attempt(event="push", head_branch=lane,
                    path=".github/workflows/pages.yml", pull_requests=[]))["manifest.json"]
                self.assertEqual(f"20261210T135136Z_0027s_{lane}_pages_123_a1", m["display_name"])

    def test_test_not_inferred_from_untrusted_branch(self):
        m = self.record(attempt(event="push", head_branch="test"))["manifest.json"]
        self.assertEqual("other", m["context"])

    def test_rerun_does_not_use_original_creation_time(self):
        r = self.record(attempt(run_attempt=2, run_started_at=None))
        self.assertEqual("unknown-time_unknown-duration_pr_8_ci_123_a2",
                         r["manifest.json"]["display_name"])
        self.assertIsNone(r["timing.json"]["queue_seconds"])

    def test_missing_first_start_uses_explicit_fallback(self):
        r = self.record(attempt(run_started_at=None))
        self.assertEqual("20261210T135134Z_unknown-duration_pr_8_ci_123_a1",
                         r["manifest.json"]["display_name"])
        self.assertEqual("created_at", r["timing.json"]["timestamp_basis"])

    def test_unmatched_pr_not_invented(self):
        for prs in ([], [{"number": 8, "head": {"sha": BASE, "repo": {"id": 42}},
                          "base": {"ref": "dev", "repo": {"id": 42}}}]):
            m = self.record(attempt(pull_requests=prs))["manifest.json"]
            self.assertIn("_pr_unknown_", m["display_name"])
            self.assertIsNone(m["pr_number"])

    def test_wall_and_parallel_job_sum_are_distinct(self):
        jobs = [job(1, "2026-12-10T13:51:36Z", "2026-12-10T13:52:01Z"),
                job(2, "2026-12-10T13:51:37Z", "2026-12-10T13:52:02Z")]
        t = self.record(jobs=jobs)["timing.json"]
        self.assertEqual(27, t["wall_seconds"])
        self.assertEqual(50, t["job_sum_seconds"])
        self.assertEqual(2, t["queue_seconds"])
        self.assertTrue(t["job_sum_complete"])

    def test_failed_cancelled_and_missing_observations(self):
        for outcome in ("failure", "cancelled", "timed_out"):
            r = self.record(attempt(conclusion=outcome), jobs_complete=False,
                            raw_logs={"observed": False, "retained": False})
            self.assertEqual(outcome, r["results.json"]["github_conclusion"])
            self.assertIn("complete-job-inventory", r["manifest.json"]["missing"])
            self.assertIn("retained-raw-logs", r["manifest.json"]["missing"])
            self.assertIsNone(r["timing.json"]["job_sum_seconds"])

    def test_wrong_attempt_or_duplicate_job_rejected(self):
        valid = job(1, None, None)
        for jobs in ([dict(valid, run_attempt=2)], [valid, valid], [dict(valid, run_id=456)]):
            with self.subTest(jobs=jobs), self.assertRaises(EvidenceError):
                self.record(jobs=jobs)

    def test_wrong_workflow_path_or_incomplete_run_rejected(self):
        for changes in ({"path": "../bad.yml"}, {"status": "in_progress"},
                        {"repository": {"id": 42, "full_name": "other/repo"}}):
            with self.subTest(changes=changes), self.assertRaises(EvidenceError):
                self.record(attempt(**changes))

    def test_candidate_files_match_manifest_and_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            records = self.record()
            output = write_candidate(root, records, SHA)
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertEqual(SHA, manifest["collector_revision"])
            self.assertEqual({"manifest.json", "configuration.json", "plan.json",
                              "decisions.json", "timing.json", "results.json", "summary.md"},
                             {p.name for p in output.iterdir()})
            for row in manifest["files"]:
                data = (output / row["path"]).read_bytes()
                self.assertEqual(row["sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual(row["size"], len(data))
            with self.assertRaises(EvidenceError):
                write_candidate(root, records, SHA)

    def test_advanced_pr_head_retains_diagnostic_name_not_historical_base(self):
        run = attempt()
        run["pull_requests"][0]["head"]["sha"] = "d" * 40
        manifest = self.record(run)["manifest.json"]
        self.assertEqual("20261210T135136Z_0027s_pr_8_ci_123_a1", manifest["display_name"])
        self.assertEqual(SHA, manifest["head_sha"])
        self.assertEqual("d" * 40, manifest["pr_association"]["head_sha"])
        self.assertFalse(manifest["pr_association"]["head_matches_attempt"])
        self.assertIsNone(manifest["base_sha"])
        self.assertIsNone(manifest["scope"])
        self.assertIn("original-pr-event-base", manifest["missing"])

    def test_ambiguous_associations_are_not_guessed(self):
        run = attempt()
        run["pull_requests"].append(dict(run["pull_requests"][0], number=9))
        manifest = self.record(run)["manifest.json"]
        self.assertEqual("pr_unknown", manifest["context"])
        self.assertIsNone(manifest["pr_number"])

    def record(self, run=None, jobs=(), **kwargs):
        run = attempt() if run is None else run
        return normalize(REPO, 123, run["run_attempt"], run, jobs,
                         raw_logs=kwargs.pop("raw_logs", RAW), **kwargs)


def attempt(**changes):
    return {
        "id": 123, "run_attempt": 1, "repository": {"id": 42, "full_name": REPO},
        "head_repository": {"id": 42}, "head_sha": SHA,
        "head_branch": "issue/8", "path": ".github/workflows/ci.yml",
        "event": "pull_request", "status": "completed", "conclusion": "success",
        "created_at": "2026-12-10T13:51:34Z",
        "run_started_at": "2026-12-10T13:51:36Z",
        "updated_at": "2026-12-10T13:52:03Z",
        "pull_requests": [{"number": 8, "head": {"ref": "issue/8", "sha": SHA, "repo": {"id": 42}},
                           "base": {"ref": "dev", "sha": BASE, "repo": {"id": 42}}}],
        **changes,
    }


def job(id, start, end, **changes):
    return {"id": id, "run_id": 123, "run_attempt": 1, "status": "completed",
            "conclusion": "success", "created_at": start, "started_at": start,
            "completed_at": end, **changes}
