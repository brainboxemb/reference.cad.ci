"""Test remote lease mechanics against an isolated file-based Git remote."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_run_evidence.publish import RemoteArchive, public_record, require_completion_event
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

    def record(self, run_id=123, **changes):
        run = attempt(id=run_id, **changes)
        rows = public_record(REPO, run_id, 1, run, [])
        return write_candidate(self.root / f"staging-{run_id}", rows, SHA)

    def test_public_projection_excludes_branch_text_and_producer_data(self):
        run = attempt(head_branch="private-branch-text", pull_requests=[])
        record = public_record(REPO, 123, 1, run, [])
        self.assertNotIn("private-branch-text", json.dumps(record))
        self.assertIsNone(record["manifest.json"]["head_ref"])
        self.assertIsNone(record["manifest.json"]["pr_association"])
        self.assertEqual("not-collected", record["configuration.json"]["availability"])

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
