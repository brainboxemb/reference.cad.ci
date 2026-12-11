"""Producer receipt captures original event without leaking event/environment."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from cad_reference_run_evidence.capture import capture, event_identity
from cad_reference_run_evidence.record import EvidenceError


HEAD = "a" * 40
BASE = "b" * 40
MERGE = "c" * 40
TREE = "d" * 40
WORKFLOW = "e" * 40


class CaptureTests(unittest.TestCase):
    def test_exact_pr_head_base_and_workflow(self):
        env, event = fixture()
        row = event_identity(env, event, head=HEAD, tree=TREE)
        self.assertEqual("pr-head", row["checkout_basis"])
        self.assertEqual(HEAD, row["pr"]["head_sha"])
        self.assertEqual(BASE, row["pr"]["base_sha"])
        self.assertEqual(MERGE, row["event_sha"])
        self.assertEqual(TREE, row["checkout_tree"])
        self.assertEqual(WORKFLOW, row["workflow_sha"])
        self.assertNotIn("never-record-this", json.dumps(row))

    def test_merge_checkout_is_distinct(self):
        env, event = fixture()
        row = event_identity(env, event, head=MERGE, tree=TREE)
        self.assertEqual("event-merge", row["checkout_basis"])
        self.assertEqual(HEAD, row["pr"]["head_sha"])
        self.assertEqual(MERGE, row["checkout_sha"])

    def test_wrong_checkout_or_repository_rejected(self):
        env, event = fixture()
        with self.assertRaises(EvidenceError):
            event_identity(env, event, head=BASE, tree=TREE)
        event["repository"]["id"] = 99
        with self.assertRaises(EvidenceError):
            event_identity(env, event, head=HEAD, tree=TREE)

    def test_configuration_is_exact_tracked_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args], text=True).strip()
            git("init", "-q")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            data = b"schema: 1\n"
            (repo / "ci.yml").write_bytes(data)
            git("add", "ci.yml")
            git("commit", "-qm", "Fixture")
            sha = git("rev-parse", "HEAD")
            env, event = fixture(sha)
            row = capture(repo, env, event, ["ci.yml"])
            self.assertEqual([{"path": "ci.yml", "source_sha": sha, "size": len(data),
                               "sha256": hashlib.sha256(data).hexdigest()}],
                             row["requested_configuration"])
            self.assertIsNone(row["effective_configuration"])
            (repo / "ci.yml").write_bytes(b"schema: 2\n")
            with self.assertRaises(EvidenceError):
                capture(repo, env, event, ["ci.yml"])
            with self.assertRaises(EvidenceError):
                capture(repo, env, event, ["../ci.yml"])


def fixture(head=HEAD):
    env = {"GITHUB_REPOSITORY": "example/fixture", "GITHUB_REPOSITORY_ID": "42",
           "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2",
           "GITHUB_EVENT_NAME": "pull_request", "GITHUB_SHA": MERGE,
           "GITHUB_WORKFLOW_SHA": WORKFLOW,
           "GITHUB_WORKFLOW_REF": "example/fixture/.github/workflows/ci.yml@refs/pull/8/merge",
           "GITHUB_REF": "refs/pull/8/merge", "SECRET": "never-record-this"}
    event = {"repository": {"id": 42}, "number": 8, "secret": "never-record-this",
             "pull_request": {"number": 8, "body": "never-record-this",
                              "head": {"ref": "issue/8", "sha": head, "repo": {"id": 42}},
                              "base": {"ref": "dev", "sha": BASE, "repo": {"id": 42}}}}
    return env, event
