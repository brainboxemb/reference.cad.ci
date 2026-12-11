"""Independent negative and positive checks for receipt ingestion."""
import copy
import hashlib
import io
import json
import unittest
from zipfile import ZipFile

from cad_reference_run_evidence.record import EvidenceError, normalize
from cad_reference_run_evidence.receipt import decode_archive, ingest, select_artifact, validate_receipt
from test_record import attempt, REPO, SHA, BASE, RAW


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.run, self.receipt = fixture()
        self.data = zip_bytes(json.dumps(self.receipt))
        self.artifact = artifact(self.run, self.data)

    def test_exact_identity_and_producer_trust(self):
        selected = select_artifact(self.run, [self.artifact])
        records = normalize(REPO, 123, 1, self.run, [], raw_logs=RAW)
        ingest(records, self.run, selected, self.data)
        self.assertEqual(self.receipt, records["producer-receipt.json"]["receipt"])
        self.assertEqual("producer-reported", records["configuration.json"]["availability"])
        self.assertIsNone(records["configuration.json"]["effective"])
        self.assertIsNone(records["manifest.json"]["base_sha"])
        self.assertIsNone(records["manifest.json"]["tested_tree"])
        self.assertEqual("partial", records["manifest.json"]["completeness"])

    def test_missing_duplicate_or_wrong_artifact(self):
        self.assertIsNone(select_artifact(self.run, []))
        with self.assertRaises(EvidenceError):
            select_artifact(self.run, [self.artifact, self.artifact])
        for bad in (dict(self.artifact, expired=True), dict(self.artifact, digest=None),
                    dict(self.artifact, workflow_run=dict(self.artifact["workflow_run"], head_sha=BASE))):
            with self.subTest(bad=bad), self.assertRaises(EvidenceError):
                select_artifact(self.run, [bad])

    def test_other_attempt_not_selected(self):
        self.assertIsNone(select_artifact(dict(self.run, run_attempt=2), [self.artifact]))

    def test_digest_and_archive_shape(self):
        with self.assertRaises(EvidenceError):
            decode_archive(self.data, "sha256:" + "0" * 64)
        for data in (zip_bytes("{}", "../receipt.json"), zip_bytes("{}", extra=True),
                     zip_bytes('{"a":1,"a":2}'), zip_bytes("x" * (128 * 1024 + 1))):
            with self.subTest(length=len(data)), self.assertRaises(EvidenceError):
                decode_archive(data, digest(data))

    def test_receipt_mismatch_and_unexpected_fields(self):
        for changes in ({"attempt": 2}, {"checkout_sha": BASE}, {"extra": "not allowed"},
                        {"workflow_ref": "other/repo/.github/workflows/ci.yml@refs/heads/main"}):
            with self.subTest(changes=changes), self.assertRaises(EvidenceError):
                validate_receipt(dict(self.receipt, **changes), self.run)

    def test_unsafe_config_and_unverified_effective_configuration_rejected(self):
        bad = copy.deepcopy(self.receipt)
        bad["requested_configuration"][0]["path"] = "../ci.yml"
        with self.assertRaises(EvidenceError):
            validate_receipt(bad, self.run)
        with self.assertRaises(EvidenceError):
            validate_receipt(dict(self.receipt, effective_configuration={"secret": "x"}), self.run)

    def test_current_pr_head_can_move_without_changing_original_receipt(self):
        self.run["pull_requests"][0]["head"]["sha"] = "9" * 40
        self.assertEqual(self.receipt, validate_receipt(self.receipt, self.run))


def fixture():
    run = attempt()
    receipt = {
        "schema": 1, "kind": "producer-receipt", "repository": REPO, "repository_id": 42,
        "run_id": 123, "attempt": 1, "event": "pull_request",
        "event_sha": "c" * 40, "source_ref": "refs/pull/8/merge",
        "checkout_sha": SHA, "checkout_tree": "d" * 40, "checkout_basis": "pr-head",
        "workflow_ref": REPO + "/.github/workflows/ci.yml@refs/pull/8/merge",
        "workflow_sha": "e" * 40,
        "pr": {"number": 8, "head_ref": "issue/8", "head_sha": SHA,
               "head_repository_id": 42, "base_ref": "dev", "base_sha": BASE},
        "requested_configuration": [{"path": "ci.yml", "source_sha": SHA,
                                     "size": 20, "sha256": "f" * 64}],
        "effective_configuration": None, "effective_configuration_reason": "RESOLUTION_OWNED_BY_CI",
    }
    return run, receipt


def zip_bytes(raw, name="receipt.json", extra=False):
    target = io.BytesIO()
    with ZipFile(target, "w") as archive:
        archive.writestr(name, raw)
        if extra:
            archive.writestr("extra.py", "not executed")
    return target.getvalue()


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def artifact(run, data):
    return {"id": 100, "name": "producer-receipt-123-1-run-evidence",
            "size_in_bytes": len(data), "digest": digest(data), "expired": False,
            "expires_at": "2027-03-10T00:00:00Z",
            "workflow_run": {"id": 123, "repository_id": 42, "head_repository_id": 42,
                             "head_sha": SHA, "head_branch": run["head_branch"]}}
