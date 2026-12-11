"""Independent expected records and invalid producer plan cases."""
import copy
import hashlib
import json
import unittest

from cad_reference_run_evidence.host_plan import ingest_plan, validate
from cad_reference_run_evidence.receipt import select_artifact
from cad_reference_run_evidence.record import EvidenceError, normalize
from test_record import REPO, SHA, RAW
from test_receipt import fixture, zip_bytes, artifact


class HostPlanTests(unittest.TestCase):

    def setUp(self):
        self.run, self.row = plan_fixture()

    def test_ingest_records_without_replaying_plan(self):
        result = self.ingest(self.row)
        self.assertEqual(self.row["plan"], result["plan.json"]["plan"])
        self.assertEqual(self.row["decisions"], result["decisions.json"]["decisions"])
        self.assertEqual(self.row["effective_configuration"],
                         result["configuration.json"]["effective"]["host-checks"])
        self.assertEqual(0.02, result["timing.json"]["host_planning"]["elapsed_seconds"])
        self.assertEqual("partial", result["manifest.json"]["completeness"])
        self.assertIn("full-repository-plan", result["manifest.json"]["missing"])
        self.assertIn("producer-results", result["manifest.json"]["missing"])
        self.assertNotIn("plan", result["manifest.json"]["missing"])

    def test_source_and_digest_mismatch(self):
        for changes in ({"source_sha": "0"*40}, {"plan_sha256": "0"*64},
                        {"elapsed_seconds": float("inf")}, {"changed_paths": ["../x"]}):
            with self.subTest(changes=changes), self.assertRaises(EvidenceError):
                self.ingest(dict(self.row, **changes))

    def test_decisions_and_matrix_must_agree(self):
        self.row["decisions"][-1]["selected"] = False
        with self.assertRaises(EvidenceError):
            self.ingest(self.row)

    def test_configuration_must_match_decision(self):
        self.row["effective_configuration"]["evaluated_host_checks"][1]["tests"] = None
        with self.assertRaises(EvidenceError):
            self.ingest(self.row)

    def test_malformed_and_duplicate_records(self):
        for value in (None, {}, [{"id": []}], self.row["effective_configuration"]["projects"] * 2):
            bad = copy.deepcopy(self.row)
            bad["effective_configuration"]["projects"] = value
            with self.subTest(value=value), self.assertRaises(EvidenceError):
                self.ingest(bad)

    def test_missing_decisions_rejected(self):
        self.row["decisions"].pop()
        with self.assertRaises(EvidenceError):
            self.ingest(self.row)

    def test_focused_selection_accepts_excluded_project(self):
        self.row["changed_paths"] = ["lib/src/a.py"]
        self.row["decisions"] = [
            {"subject": "project:cad", "selected": False, "reason": "ROOT_UNCHANGED"},
            {"subject": "project:lib", "selected": True, "reason": "ROOT_CHANGED"},
            self.row["decisions"][-1],
        ]
        self.row["effective_configuration"]["evaluated_host_checks"].pop(0)
        self.row["plan"]["without_host_tests"] = []
        self.row["plan_sha256"] = hashlib.sha256(json.dumps(self.row["plan"], sort_keys=True,
            separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(self.row, validate(self.row, self.run))

    def ingest(self, row):
        data = zip_bytes(json.dumps(row), "host-plan.json")
        a = dict(artifact(self.run, data), name="host-plan-123-1-multi-root")
        selected = select_artifact(self.run, [a], kind="host-plan", owner="multi-root")
        records = normalize(REPO, 123, 1, self.run, [], raw_logs=RAW)
        return ingest_plan(records, self.run, selected, data)


def plan_fixture():
    run, _ = fixture()
    plan = {"include": [{"project": "lib"}], "without_host_tests": ["cad"]}
    row = {
        "schema": 1, "kind": "host-check-plan", "owner": "ci", "scope": "host-checks-only",
        "source_sha": SHA, "source_identity_basis": "producer-checkout",
        "changed_paths": None, "elapsed_seconds": 0.02,
        "effective_configuration": {
            "modules_root": "modules", "build_root": "build",
            "projects": [{"id": "cad", "path": "cad", "profile": "catalog"},
                         {"id": "lib", "path": "lib", "profile": "library"}],
            "evaluated_host_checks": [
                {"project": "cad", "profile": "catalog", "test_requested": True,
                 "source": None, "tests": None},
                {"project": "lib", "profile": "library", "test_requested": True,
                 "source": "src", "tests": "tests"},
            ],
        },
        "decisions": [
            {"subject": "project:cad", "selected": True, "reason": "FULL_REQUESTED"},
            {"subject": "project:cad:host-tests", "selected": False,
             "reason": "HOST_TESTS_NOT_CONFIGURED"},
            {"subject": "project:lib", "selected": True, "reason": "FULL_REQUESTED"},
            {"subject": "project:lib:host-tests", "selected": True, "reason": "HOST_TESTS_SELECTED"},
        ],
        "plan": plan,
        "plan_sha256": hashlib.sha256(json.dumps(plan, sort_keys=True,
            separators=(",", ":")).encode()).hexdigest(),
    }
    return run, row
