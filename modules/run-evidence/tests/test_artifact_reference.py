"""Artifact reference validation and projection isolation."""
import json
import unittest
from unittest.mock import Mock, patch

from cad_reference_run_evidence.artifact_reference import artifact_reference
from cad_reference_run_evidence.publish import collect_projections
from cad_reference_run_evidence.record import EvidenceError
from test_record import REPO, SHA, attempt


DIGEST = "sha256:" + "c" * 64


class ArtifactReferenceTests(unittest.TestCase):
    def test_exact_attempt_names_and_expiration(self):
        for run in (attempt(), attempt(path=".github/workflows/scenario.yml", run_attempt=2)):
            with self.subTest(path=run["path"]):
                expected = artifact(run)
                wrong = {**expected, "name": expected["name"] + "-wrong"}
                ref = artifact_reference(run, [wrong, expected])
                self.assertEqual("available", ref["availability"])
                self.assertEqual(789, ref["artifact_id"])
                self.assertEqual(DIGEST, ref["digest"])
                self.assertEqual(100, ref["size_in_bytes"])
                self.assertFalse(ref["content_verified"])
                self.assertNotIn("name", ref)
                self.assertNotIn("workflow_run", ref)
                self.assertEqual("expired", artifact_reference(
                    run, [{**expected, "expired": True}])["availability"])
                self.assertEqual("missing", artifact_reference(run, [wrong])["availability"])

    def test_reject_ambiguous_wrong_time_and_identity(self):
        run = attempt()
        valid = artifact(run)
        cases = ([valid, valid], [artifact(run, created_at="2026-12-10T13:51:35Z")],
                 [artifact(run, created_at="2026-12-10T13:52:04Z")],
                 [artifact(run, workflow_run={**valid["workflow_run"], "head_sha": "b" * 40})],
                 [artifact(run, digest="secret text")], [artifact(run, expired="false")],
                 [artifact(run, expires_at="invalid")], [artifact(run, size_in_bytes=999999)],
                 [artifact(run, id=True)], [None])
        for inventory in cases:
            with self.subTest(inventory=inventory):
                ref = artifact_reference(run, inventory)
                self.assertEqual("rejected", ref["availability"])
                self.assertNotIn("artifact_id", ref)
                self.assertNotIn("digest", ref)

    def test_single_inventory_and_no_producer_content_in_public_projection(self):
        run = attempt(path=".github/workflows/scenario.yml")
        client = Mock()
        client.attempt.return_value = run
        client.jobs.return_value = []
        client.artifacts.return_value = [artifact(run)]

        def ingest(records, *_args, **kwargs):
            self.assertIs(client.artifacts.return_value, kwargs["inventory"])
            records["plan.json"]["private_marker"] = "producer content"

        with patch("cad_reference_run_evidence.publish.ingest_job", side_effect=ingest):
            metadata, diagnostics = collect_projections(client, REPO, 123, 1,
                                                        collect_job=True, collect_reference=True)
        client.artifacts.assert_called_once_with(run)
        self.assertEqual("available", metadata["manifest.json"]["diagnostic_artifact"]["availability"])
        self.assertEqual(metadata["manifest.json"]["diagnostic_artifact"],
                         diagnostics["manifest.json"]["diagnostic_artifact"])
        self.assertNotIn("private_marker", json.dumps(metadata))
        self.assertIn("private_marker", json.dumps(diagnostics))

    def test_unavailable_inventory_is_explicit_and_never_retried_by_diagnostics(self):
        client = Mock()
        run = attempt(path=".github/workflows/scenario.yml")
        client.attempt.return_value = run
        client.jobs.return_value = []
        client.artifacts.side_effect = EvidenceError("unavailable")
        with patch("cad_reference_run_evidence.publish.ingest_job") as ingest:
            metadata, diagnostics = collect_projections(client, REPO, 123, 1,
                                                        collect_job=True, collect_reference=True)
        ingest.assert_not_called()
        client.artifacts.assert_called_once_with(run)
        self.assertEqual("unavailable", metadata["manifest.json"]["diagnostic_artifact"]["availability"])
        self.assertEqual("rejected-or-unavailable", diagnostics["manifest.json"]["job_plan"]["availability"])

    def test_default_projection_does_not_change(self):
        client = Mock()
        client.attempt.return_value = attempt()
        client.jobs.return_value = []
        metadata, diagnostics = collect_projections(client, REPO, 123, 1)
        self.assertNotIn("diagnostic_artifact", metadata["manifest.json"])
        self.assertIsNone(diagnostics)
        client.artifacts.assert_not_called()


def artifact(run, **changes):
    name = (f"scenario-suite-{run['id']}-a{run['run_attempt']}"
            if run["path"].endswith("scenario.yml")
            else f"acceptance-timing-{run['id']}-{run['run_attempt']}")
    return {"id": 789, "name": name, "digest": DIGEST, "size_in_bytes": 100,
            "expired": False, "created_at": "2026-12-10T13:51:50Z",
            "expires_at": "2027-03-10T13:51:50Z",
            "workflow_run": {"id": run["id"], "repository_id": 42,
                             "head_repository_id": 42, "head_sha": SHA,
                             "head_branch": run["head_branch"]},
            **changes}
