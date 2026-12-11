"""Test remote lease mechanics against an isolated file-based Git remote."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from cad_reference_run_evidence.publish import RemoteArchive, append_metadata, collect_projections, collect_public, public_record, require_completion_event, require_collector_checkout
from cad_reference_run_evidence.record import EvidenceError, write_candidate
from test_record import REPO, SHA, attempt


class RemoteArchiveTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.remote = self.root / "remote.git"
        subprocess.run(["git", "init", "--bare", "-q", str(self.remote)], check=True)
        self.publisher = RemoteArchive(str(self.remote))

    def test_public_projection_excludes_branch_text_and_producer_data(self):
        run = attempt(head_branch="private-branch-text", pull_requests=[])
        record = public_record(REPO, 123, 1, run, [])
        self.assertNotIn("private-branch-text", json.dumps(record))
        self.assertIsNone(record["manifest.json"]["head_ref"])
        self.assertIsNone(record["manifest.json"]["pr_association"])
        self.assertEqual("not-collected", record["configuration.json"]["availability"])

    def test_diagnostics_and_public_archive_are_independent(self):
        client = Mock()
        client.attempt.return_value = attempt(path=".github/workflows/scenario.yml")
        client.jobs.return_value = []

        def ingest(records, *_args):
            records["manifest.json"]["job_plan"] = {"availability": "producer-reported"}
            records["manifest.json"]["missing"].append("diagnostic-only-marker")
            records["plan.json"]["producer_marker"] = "diagnostic-only-marker"
            records["results.json"]["producer_results"] = {"marker": "diagnostic-only-marker"}

        with patch("cad_reference_run_evidence.publish.ingest_job", side_effect=ingest):
            metadata, diagnostics = collect_projections(client, REPO, 123, 1, collect_job=True)
        client.attempt.assert_called_once_with(123, 1)
        client.jobs.assert_called_once_with(123, 1)
        self.assertIn("diagnostic-only-marker", json.dumps(diagnostics))
        self.assertNotIn("diagnostic-only-marker", json.dumps(metadata))
        with self.assertRaises(EvidenceError):
            append_metadata(self.publisher, diagnostics, SHA)
        result = append_metadata(self.publisher, metadata, SHA)
        self.assertEqual("appended", result["status"])
        for name in ("manifest.json", "plan.json", "results.json", "summary.md"):
            raw = subprocess.check_output(["git", "-C", str(self.remote), "show",
                                           f"{result['commit']}:{result['path']}/{name}"])
            self.assertNotIn(b"diagnostic-only-marker", raw)
        self.assertEqual("unchanged", append_metadata(self.publisher, metadata, SHA)["status"])

    def test_rejected_diagnostics_cannot_mutate_public_metadata(self):
        client = Mock()
        client.attempt.return_value = attempt(path=".github/workflows/scenario.yml")
        client.jobs.return_value = []

        def reject(records, *_args):
            records["plan.json"]["marker"] = "rejected-marker"
            raise EvidenceError("invalid producer input")

        with patch("cad_reference_run_evidence.publish.ingest_job", side_effect=reject):
            metadata, diagnostics = collect_projections(client, REPO, 123, 1, collect_job=True)
        self.assertNotIn("rejected-marker", json.dumps(metadata))
        self.assertNotIn("rejected-marker", json.dumps(diagnostics))
        self.assertEqual({"availability": "rejected-or-unavailable"},
                         diagnostics["manifest.json"]["job_plan"])
        self.assertEqual("appended", append_metadata(self.publisher, metadata, SHA)["status"])

    def test_remote_append_and_repeat(self):
        record = self.record()
        one = self.publisher.append(record)
        self.assertEqual("appended", one["status"])
        self.assertEqual("unchanged", self.publisher.append(record)["status"])
        two = self.publisher.append(self.record(124, conclusion="failure"))
        self.assertEqual("appended", two["status"])
        parent = subprocess.check_output(["git", "-C", str(self.remote), "rev-parse",
                                          two["commit"]+"^"], text=True).strip()
        self.assertEqual(one["commit"], parent)

    def test_scoped_archive_migrates_existing_flat_records(self):
        ci = self.record()
        scenario = self.record(124, path=".github/workflows/scenario.yml")
        one = self.publisher.append(ci)
        two = self.publisher.append(scenario)
        scopes = (".github/workflows/ci.yml=_local_root",
                  ".github/workflows/scenario.yml=fixtures/minimal")
        scoped = RemoteArchive(str(self.remote), scopes=scopes)
        three = scoped.append(self.record(125))
        self.assertEqual("appended", three["status"])

        def read(path, commit=three["commit"]):
            return subprocess.check_output(["git", "-C", str(self.remote), "show",
                                           f"{commit}:{path}"])

        index = json.loads(read("index.json"))
        for key, scope, previous, original in (
                ("42/123/1", "_local_root", one, ci),
                ("42/124/1", "fixtures/minimal", two, scenario)):
            entry = index["runs"][key]
            self.assertEqual(scope + "/" + previous["path"], entry["path"])
            for file in original.iterdir():
                self.assertEqual(file.read_bytes(), read(entry["path"] + "/" + file.name))
                self.assertEqual(file.read_bytes(), read(previous["path"] + "/" + file.name,
                                                        previous["commit"]))
        self.assertEqual({"42/123/1", "42/125/1"},
                         set(json.loads(read("_local_root/index.json"))["runs"]))
        self.assertEqual({"42/124/1"},
                         set(json.loads(read("fixtures/minimal/index.json"))["runs"]))
        paths = subprocess.check_output(["git", "-C", str(self.remote), "ls-tree", "-r",
                                         "--name-only", three["commit"]], text=True)
        self.assertFalse(any(path.startswith("runs/") for path in paths.splitlines()))
        self.assertEqual("unchanged", scoped.append(ci)["status"])
        with self.assertRaises(EvidenceError):
            self.publisher.append(self.record(126))

    def test_scoped_archive_rejects_bad_mapping_and_unknown_workflow(self):
        for scopes in ((".github/workflows/ci.yml=../escape",),
                       (".github/workflows/ci.yml=_local_root",
                        ".github/workflows/ci.yml=fixtures/minimal")):
            with self.assertRaises(EvidenceError):
                RemoteArchive(str(self.remote), scopes=scopes)
        scoped = RemoteArchive(str(self.remote), scopes=(".github/workflows/ci.yml=_local_root",))
        with self.assertRaises(EvidenceError):
            scoped.append(self.record(path=".github/workflows/scenario.yml"))

    def test_scoped_mapping_is_stable_and_competing_writers_are_preserved(self):
        scopes = (".github/workflows/ci.yml=_local_root",
                  ".github/workflows/scenario.yml=fixtures/minimal")
        scoped = RemoteArchive(str(self.remote), scopes=scopes)
        ci, scenario = self.record(), self.record(124, path=".github/workflows/scenario.yml")
        original = scoped._invoke
        raced = False

        def invoke(repo, *args):
            nonlocal raced
            if args[0] == "push" and not raced:
                raced = True
                RemoteArchive(str(self.remote), scopes=scopes).append(scenario)
            return original(repo, *args)

        with patch.object(scoped, "_invoke", side_effect=invoke):
            result = scoped.append(ci)
        self.assertTrue(raced)
        index = json.loads(subprocess.check_output(
            ["git", "-C", str(self.remote), "show", result["commit"] + ":index.json"]))
        self.assertEqual({"42/123/1", "42/124/1"}, set(index["runs"]))
        self.assertTrue(index["runs"]["42/123/1"]["path"].startswith("_local_root/"))
        self.assertTrue(index["runs"]["42/124/1"]["path"].startswith("fixtures/minimal/"))
        swapped = RemoteArchive(str(self.remote), scopes=(
            ".github/workflows/ci.yml=fixtures/minimal",
            ".github/workflows/scenario.yml=_local_root"))
        with self.assertRaisesRegex(EvidenceError, "mapping cannot be changed"):
            swapped.append(self.record(125))

    def test_scoped_repeat_can_migrate_without_new_record(self):
        ci = self.record()
        self.publisher.append(ci)
        scoped = RemoteArchive(str(self.remote), scopes=(".github/workflows/ci.yml=_local_root",))
        result = scoped.append(ci)
        self.assertEqual("migrated", result["status"])
        self.assertTrue(result["path"].startswith("_local_root/runs/"))
        self.assertEqual("unchanged", scoped.append(ci)["status"])

    def test_remote_competing_writer_is_preserved(self):
        one, two = self.record(), self.record(124)
        original = self.publisher._invoke
        raced = False
        def invoke(repo, *args):
            nonlocal raced
            if args[0] == "push" and not raced:
                raced = True
                RemoteArchive(str(self.remote)).append(two)
            return original(repo, *args)
        with patch.object(self.publisher, "_invoke", side_effect=invoke):
            result = self.publisher.append(one)
        index = json.loads(subprocess.check_output(
            ["git", "-C", str(self.remote), "show", result["commit"]+":index.json"]))
        self.assertEqual({"42/123/1", "42/124/1"}, set(index["runs"]))

    def test_failed_remote_write_is_not_reported_as_success(self):
        record = self.record()
        original = self.publisher._invoke
        def invoke(repo, *args):
            if args[0] == "push":
                return subprocess.CompletedProcess(args, 1, b"", b"denied")
            return original(repo, *args)
        with patch.object(self.publisher, "_invoke", side_effect=invoke):
            with self.assertRaisesRegex(EvidenceError, "denied"):
                self.publisher.append(record)

    def test_completion_event_binds_exact_repository_run_and_attempt(self):
        env = {"GITHUB_EVENT_NAME": "workflow_run", "GITHUB_REF": "refs/heads/main",
               "GITHUB_REPOSITORY": REPO,
               "GITHUB_WORKFLOW_REF": REPO + "/.github/workflows/log.yml@refs/heads/main"}
        event = {"action": "completed", "repository": {"full_name": REPO},
                 "workflow_run": {"id": 123, "run_attempt": 2, "status": "completed",
                                  "path": ".github/workflows/ci.yml",
                                  "repository": {"full_name": REPO}}}
        require_completion_event(env, event, REPO, 123, 2, SHA)
        with self.assertRaises(EvidenceError):
            require_completion_event(env, event, REPO, 123, 1, SHA)
        with self.assertRaises(EvidenceError):
            require_completion_event(dict(env, GITHUB_REF="refs/heads/dev"),
                                     event, REPO, 123, 2, SHA)

    def test_scenario_completion_and_collector_allowlist(self):
        env = {"GITHUB_EVENT_NAME": "workflow_run", "GITHUB_REF": "refs/heads/main",
               "GITHUB_REPOSITORY": REPO,
               "GITHUB_WORKFLOW_REF": REPO + "/.github/workflows/log.yml@refs/heads/main"}
        for path in (".github/workflows/ci.yml", ".github/workflows/scenario.yml",
                     ".github/workflows/log.yml", ".github/workflows/pages.yml"):
            with self.subTest(path=path):
                row = attempt(path=path)
                event = {"action": "completed", "repository": {"full_name": REPO},
                         "workflow_run": row}
                client = Mock()
                client.attempt.return_value = row
                client.jobs.return_value = []
                if path.endswith(("/ci.yml", "/scenario.yml")):
                    require_completion_event(env, event, REPO, 123, 1, SHA)
                    record = collect_public(client, REPO, 123, 1)
                    self.assertEqual(path, record["manifest.json"]["workflow_path"])
                else:
                    with self.assertRaises(EvidenceError):
                        require_completion_event(env, event, REPO, 123, 1, SHA)
                    with self.assertRaises(EvidenceError):
                        collect_public(client, REPO, 123, 1)
                    client.jobs.assert_not_called()

    def test_cancelled_run_retained_when_job_inventory_unavailable(self):
        client = Mock()
        client.attempt.return_value = attempt(conclusion="cancelled")
        client.jobs.side_effect = EvidenceError("API unavailable")
        result = collect_public(client, REPO, 123, 1)
        self.assertEqual("cancelled", result["manifest.json"]["conclusion"])
        self.assertFalse(result["results.json"]["jobs_inventory_complete"])
        self.assertIn("complete-job-inventory", result["manifest.json"]["missing"])
        self.assertIsNone(result["timing.json"]["job_sum_seconds"])

    def test_invalid_run_identity_rejected_before_jobs_api(self):
        client = Mock()
        client.attempt.return_value = attempt(id=456)
        with self.assertRaises(EvidenceError):
            collect_public(client, REPO, 123, 1)
        client.jobs.assert_not_called()

    def test_public_timestamp_projection_does_not_store_arbitrary_text(self):
        row = {"id": 1, "run_id": 123, "run_attempt": 1, "status": "completed",
               "conclusion": "cancelled", "created_at": "not-a-timestamp",
               "started_at": "2026-12-10T14:51:36+01:00", "completed_at": None}
        result = public_record(REPO, 123, 1, attempt(updated_at="private-text"), [row])
        timing = result["timing.json"]
        self.assertIsNone(timing["attempt_updated_at"])
        self.assertIsNone(timing["wall_seconds"])
        self.assertIsNone(timing["jobs"][0]["created_at"])
        self.assertEqual("2026-12-10T13:51:36Z", timing["jobs"][0]["started_at"])
        self.assertNotIn("private-text", json.dumps(result))
        self.assertNotIn("not-a-timestamp", json.dumps(result))

    def test_collector_checkout_pin_is_verified(self):
        with patch("cad_reference_run_evidence.publish.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, SHA + "\n", "")):
            require_collector_checkout(SHA)
            with self.assertRaises(EvidenceError):
                require_collector_checkout("b" * 40)

    def record(self, run_id=123, **changes):
        run = attempt(id=run_id, **changes)
        rows = public_record(REPO, run_id, 1, run, [])
        return write_candidate(self.root / f"staging-{run_id}", rows, SHA)
