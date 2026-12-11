"""Independent bounded Job evidence tests; no producer execution."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch
import unittest
from zipfile import ZipFile

from cad_reference_run_evidence.job_results import decode_plan, ingest_job, validate_plan, validate_result
from cad_reference_run_evidence.publish import collect_public, main, public_record
from cad_reference_run_evidence.record import EvidenceError
from test_record import REPO, SHA, attempt


class JobEvidenceTests(unittest.TestCase):

    def setUp(self):
        self.run = attempt(path=".github/workflows/scenario.yml", event="workflow_dispatch",
                           head_branch="main", pull_requests=[])
        self.job = {
            "schema": 1, "kind": "job-plan", "id": "skipped", "project": "minimal",
            "source_sha": SHA,
            "owner": {"root": "roots/minimal", "source": "roots/minimal/src",
                      "tests": "roots/minimal/tests"},
            "configuration": {k: "a" * 64 for k in (
                "ci.yml", "roots/minimal/ci.yml", "roots/minimal/build.yml", "roots/minimal/tasks.yml")},
            "execution": {"scheduler": "github-matrix", "fail_fast": False},
            "tasks": [
                {"id": "pass", "task": "success", "selected": True,
                 "reason": "REQUESTED", "test": "test_success.py"},
                {"id": "omit", "task": "failure", "selected": False,
                 "reason": "NOT_REQUESTED", "test": "test_failure.py"}],
        }
        self.job["plan_sha256"] = hashlib.sha256(json.dumps(
            self.job, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.plan = {"job.json": self.job,
                     "request.json": [{k: t[k] for k in ("id", "task", "selected")}
                                      for t in self.job["tasks"]],
                     "reference-target.json": {"schema": 1, "repository": "brainboxemb/reference.cad.ci",
                                               "branch": "main", "reference_sha": "b" * 40,
                                               "candidate_version": "0.0.0"}}
        self.jobs = [
            {"id": 11, "run_id": 123, "run_attempt": 1, "status": "completed", "conclusion": "success",
             "name": "Task (pass)", "steps": [
                 {"name": "Execute selected test", "conclusion": "success"},
                 {"name": "Record explicitly skipped task", "conclusion": "skipped"}]},
            {"id": 12, "run_id": 123, "run_attempt": 1, "status": "completed", "conclusion": "success",
             "name": "Task (omit)", "steps": [
                 {"name": "Execute selected test", "conclusion": "skipped"},
                 {"name": "Record explicitly skipped task", "conclusion": "success"}]},
        ]
        self.client = Mock()
        self.client.attempt.return_value = self.run
        self.client.jobs.return_value = self.jobs
        self.payloads = {}
        self.artifacts = []
        self.add("job-plan-123-a1", self.plan)
        self.add("task-result-123-a1-pass", {"task-result.json": self.result("pass", "success")})
        self.add("task-result-123-a1-omit", {"task-result.json": self.result("omit", "skipped")})
        self.client.artifacts.return_value = self.artifacts
        self.client.download_receipt.side_effect = lambda a: self.payloads[a["id"]]

    def test_standalone_consumer_plan_and_legacy_plan(self):
        self.assertEqual(self.job, validate_plan(self.plan, self.run)[0])
        standalone = copy.deepcopy(self.plan)
        job = standalone["job.json"]
        job["owner"] = {"root": ".", "source": "src", "tests": "tests"}
        job["configuration"] = {name: "a" * 64 for name in
                                ("ci.yml", "build.yml", "tasks.yml")}
        job.pop("plan_sha256")
        job["plan_sha256"] = hashlib.sha256(json.dumps(
            job, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(job, validate_plan(standalone, self.run)[0])
        job["owner"]["source"] = "../src"
        with self.assertRaises(EvidenceError):
            validate_plan(standalone, self.run)

    def test_registry_free_plans_and_historical_compatibility(self):
        self.assertEqual(self.job, validate_plan(self.plan, self.run)[0])
        for standalone in (False, True):
            with self.subTest(standalone=standalone):
                data = copy.deepcopy(self.plan)
                job = data["job.json"]
                if standalone:
                    job["owner"] = {"root": ".", "source": "src", "tests": "tests"}
                    job["configuration"] = {name: "a" * 64 for name in ("ci.yml", "build.yml")}
                else:
                    job["configuration"].pop("roots/minimal/tasks.yml")
                for task in job["tasks"]:
                    task["test"] = f"test_{task['task']}.py"
                def rehash():
                    job.pop("plan_sha256", None)
                    job["plan_sha256"] = hashlib.sha256(json.dumps(
                        job, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                rehash()
                self.assertEqual(job, validate_plan(data, self.run)[0])
                job["tasks"][0]["test"] = "test_unrelated.py"
                rehash()
                with self.assertRaises(EvidenceError):
                    validate_plan(data, self.run)

    def test_read_only_plan_results_and_observed_skipped_step(self):
        records = collect_public(self.client, REPO, 123, 1, collect_job=True)
        self.assertEqual("read-only-job-diagnostics", records["manifest.json"]["publication_profile"])
        self.assertEqual(self.job, records["plan.json"]["job"])
        self.assertEqual(self.job["configuration"], records["configuration.json"]["effective"]["job_configuration_hashes"])
        rows = records["results.json"]["producer_results"]["tasks"]
        self.assertEqual(["success", "skipped"], [r["receipt"]["status"] for r in rows])
        self.assertEqual(["success", "skipped"], [r["github"]["execution"] for r in rows])
        self.assertEqual([11, 12], [r["github"]["job_id"] for r in rows])
        self.assertEqual(["REQUESTED", "NOT_REQUESTED"], [r["reason"] for r in records["decisions.json"]["decisions"]])
        self.assertEqual(2, len(records["timing.json"]["task_spans"]))
        self.assertIn("independent-job-result-verification", records["manifest.json"]["missing"])
        self.assertNotIn("producer-results", records["manifest.json"]["missing"])
        self.assertEqual("success", records["manifest.json"]["conclusion"])

    def test_public_projection_never_downloads_job_artifacts(self):
        records = collect_public(self.client, REPO, 123, 1)
        self.client.artifacts.assert_not_called()
        self.assertIsNone(records["results.json"]["producer_results"])
        self.assertEqual("github-observed-metadata-only", records["manifest.json"]["publication_profile"])
        self.client.download_receipt.assert_not_called()

    def test_combined_cli_retains_diagnostics_and_only_appends_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            event = root / "event.json"
            event.write_text(json.dumps({"action": "completed", "repository": {"full_name": REPO},
                                         "workflow_run": self.run}))
            env = {"GITHUB_EVENT_NAME": "workflow_run", "GITHUB_REF": "refs/heads/main",
                   "GITHUB_REPOSITORY": REPO, "GITHUB_EVENT_PATH": str(event),
                   "GITHUB_WORKFLOW_REF": REPO + "/.github/workflows/log.yml@refs/heads/main",
                   "GH_TOKEN": "fixture-token"}
            output = root / "diagnostics"

            def append(folder):
                manifest = json.loads((folder / "manifest.json").read_text())
                self.assertEqual("github-observed-metadata-only", manifest["publication_profile"])
                self.assertNotIn("job_plan", manifest)
                self.assertIsNone(json.loads((folder / "results.json").read_text())["producer_results"])
                self.assertEqual("not-collected",
                                 json.loads((folder / "plan.json").read_text())["availability"])
                return {"status": "appended"}

            with patch.dict(os.environ, env, clear=True), patch("sys.argv", [
                    "publish", "--repository", REPO, "--run-id", "123", "--attempt", "1",
                    "--collector-revision", SHA, "--publish", "--collect-job", "--output", str(output)]), \
                    patch("cad_reference_run_evidence.publish.GitHub", return_value=self.client), \
                    patch("cad_reference_run_evidence.publish.require_collector_checkout") as checkout, \
                    patch("cad_reference_run_evidence.publish.RemoteArchive") as publisher:
                publisher.return_value.append.side_effect = append
                main()
            checkout.assert_called_once_with(SHA)
            publisher.return_value.append.assert_called_once()
            self.client.attempt.assert_called_once_with(123, 1)
            self.client.jobs.assert_called_once_with(123, 1)
            folder, = output.iterdir()
            manifest = json.loads((folder / "manifest.json").read_text())
            self.assertEqual("read-only-job-diagnostics", manifest["publication_profile"])
            self.assertEqual(self.job, json.loads((folder / "plan.json").read_text())["job"])

    def test_missing_and_rejected_task_receipts_keep_partial_evidence(self):
        self.artifacts.pop()
        self.payloads[2] = b"corrupted"
        records = collect_public(self.client, REPO, 123, 1, collect_job=True)
        rows = records["results.json"]["producer_results"]["tasks"]
        self.assertEqual(["rejected-or-unavailable", "missing"], [r["availability"] for r in rows])
        self.assertEqual("skipped", rows[1]["github"]["execution"])
        self.assertIn("producer-results", records["manifest.json"]["missing"])
        self.assertEqual([], records["timing.json"]["task_spans"])

    def test_bad_plan_or_cross_attempt_artifact_not_adopted(self):
        self.artifacts[0]["name"] = "job-plan-123-a2"
        rows = collect_public(self.client, REPO, 123, 1, collect_job=True)
        self.assertEqual("missing", rows["manifest.json"]["job_plan"]["availability"])
        self.artifacts[0]["name"] = "job-plan-123-a1"
        self.artifacts[0]["workflow_run"]["head_sha"] = "c" * 40
        rows = collect_public(self.client, REPO, 123, 1, collect_job=True)
        self.assertEqual("rejected-or-unavailable", rows["manifest.json"]["job_plan"]["availability"])

    def test_unexpected_members_and_modified_plan_rejected(self):
        data = zipped({**self.plan, "../escape": {}})
        with self.assertRaises(EvidenceError):
            decode_plan(data, {"digest": "sha256:" + hashlib.sha256(data).hexdigest()})
        for key, value in (("source_sha", "c" * 40), ("id", "../bad"),
                           ("plan_sha256", "0" * 64)):
            changed = copy.deepcopy(self.plan)
            changed["job.json"][key] = value
            with self.assertRaises(EvidenceError):
                validate_plan(changed, self.run)

    def test_result_must_match_plan_selection_and_actual_exit_status(self):
        row = self.result("omit", "success")
        with self.assertRaises(EvidenceError):
            validate_result(row, self.job, self.job["tasks"][1])
        row = self.result("pass", "success")
        row["exit_code"] = 1
        with self.assertRaises(EvidenceError):
            validate_result(row, self.job, self.job["tasks"][0])

    def test_grouped_suite_reads_one_artifact_without_inventing_task_jobs(self):
        plan = copy.deepcopy(self.job)
        plan["execution"]["scheduler"] = "local"
        plan["plan_sha256"] = hashlib.sha256(json.dumps(
            {k: v for k, v in plan.items() if k != "plan_sha256"},
            sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        summary = {"schema": 1, "kind": "scenario-suite", "selection": "skipped",
                   "reference_sha": "b" * 40, "source_sha": SHA, "elapsed_seconds": 0.6,
                   "scenarios": [{"scenario": "skipped", "actual_conclusion": "success",
                                  "expected_conclusion": "success", "plan_seconds": 0.01,
                                  "execution_seconds": 0.5, "verification_seconds": 0.01,
                                  "tasks": 2, "selected_tasks": 1}]}
        bundle = {"suite.json": summary, "reference-target.json": self.plan["reference-target.json"],
                  "skipped/job.json": plan}
        for ident, status in (("pass", "success"), ("omit", "skipped")):
            row = self.result(ident, status)
            row["plan_sha256"] = plan["plan_sha256"]
            bundle[f"skipped/results/{ident}/task-result.json"] = row
        self.add("scenario-suite-123-a1", bundle)
        records = collect_public(self.client, REPO, 123, 1, collect_job=True)
        self.assertEqual(summary, records["timing.json"]["suite"])
        self.assertEqual(2, len(records["timing.json"]["task_spans"]))
        self.assertEqual(["success", "skipped"], [
            t["status"] for t in records["results.json"]["producer_results"]["scenarios"][0]["tasks"]])
        self.client.download_receipt.assert_called_once()
        bundle["unexpected.json"] = {}
        self.artifacts.pop()
        self.add("scenario-suite-123-a1", bundle)
        rejected = collect_public(self.client, REPO, 123, 1, collect_job=True)
        self.assertEqual("rejected-or-unavailable", rejected["manifest.json"]["job_plan"]["availability"])

    def result(self, ident, status):
        return {"schema": 1, "kind": "task-result", "source_sha": SHA,
                "job_id": "skipped", "project": "minimal", "plan_sha256": self.job["plan_sha256"],
                "task_id": ident, "status": status, "exit_code": 0, "elapsed_seconds": 0.125}

    def add(self, name, files):
        raw = zipped(files)
        ident = len(self.artifacts) + 1
        self.payloads[ident] = raw
        self.artifacts.append({"id": ident, "name": name, "expired": False,
            "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
            "size_in_bytes": len(raw), "expires_at": "2027-03-10T00:00:00Z",
            "workflow_run": {"id": 123, "repository_id": 42, "head_repository_id": 42,
                             "head_sha": SHA, "head_branch": "main"}})


def zipped(files):
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:
        for path, content in files.items():
            archive.writestr(path, json.dumps(content))
    return out.getvalue()
