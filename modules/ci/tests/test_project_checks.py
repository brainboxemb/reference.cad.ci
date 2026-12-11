"""Actual subprocess host checks on separate project roots."""

import json
import hashlib
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from cad_reference_ci.ci import plan_host_checks, run_projects
from cad_reference_ci.project_checks import plan, resolve_plan, run
from cad_reference_ci.roots import ConfigError


class ProjectChecks(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        (self.repo / "ci.yml").write_text(
            "schema: 1\nroots:\n  modules: modules\n  output: build\n"
            "  projects:\n    lib: lib\n    tool: tool\n    cad: cad\n")
        for name, profile in (("lib", "library"), ("tool", "tool"), ("cad", "catalog")):
            root = self.repo / name
            (root / "src").mkdir(parents=True)
            (root / "tests").mkdir()
            (root / "ci.yml").write_text(
                f"schema: 1\nprofile: {profile}\nroots:\n  source: src\n"
                + ("  tests: tests\n" if name != "cad" else ""))
            (root / "build.yml").write_text("schema: 1\ntasks: [test]\n")
            (root / "src" / "fixture.py").write_text(f"VALUE = {1 if name == 'lib' else 2}\n")
            (root / "tests" / "test_fixture.py").write_text(
                "import unittest\nfrom fixture import VALUE\n"
                "class Check(unittest.TestCase):\n"
                "    def test_value(self):\n"
                f"        self.assertEqual(VALUE, {1 if name == 'lib' else 2})\n")
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("add", ".")
        self.git("commit", "-qm", "Fixture")

    def test_discovered_local_host_checks_and_uncovered_root(self):
        self.assertEqual(
            {"include": [{"project": "lib"}, {"project": "tool"}],
             "without_host_tests": ["cad"]}, plan(self.repo))
        self.assertEqual({"include": [{"project": "tool"}], "without_host_tests": []},
                         plan(self.repo, ["tool/src/fixture.py"]))

    def test_project_source_and_evidence_are_isolated(self):
        for name in ("lib", "tool"):
            result = run(self.repo, "test", name)
            self.assertEqual(self.repo / "build" / "test" / name / "host-tests.json", result)
            evidence = json.loads(result.read_text())
            self.assertEqual("passed", evidence["status"])
            self.assertEqual(name, evidence["project"])
            self.assertEqual(self.git("rev-parse", "HEAD").strip(), evidence["source_sha"])
        self.assertFalse((self.repo / "build/dev").exists())

    def test_failed_project_evidence_does_not_replace_other_root(self):
        result = run(self.repo, "test", "lib")
        previous = result.read_bytes()
        (self.repo / "tool" / "src" / "fixture.py").write_text("VALUE = 99\n")
        self.git("add", "tool")
        self.git("commit", "-qm", "Failing candidate")
        with self.assertRaises(subprocess.CalledProcessError):
            run(self.repo, "test", "tool")
        failure = json.loads((self.repo / "build/test/tool/host-tests.json").read_text())
        self.assertEqual("failed", failure["status"])
        self.assertEqual(previous, result.read_bytes())

    def test_no_host_checks_is_not_success(self):
        with self.assertRaises(ConfigError):
            run(self.repo, "test", "cad")

    def test_missing_configured_test_files_rejected(self):
        (self.repo / "lib/tests/test_fixture.py").unlink()
        with self.assertRaises(ConfigError):
            plan(self.repo)

    def test_dirty_product_cannot_claim_committed_source_evidence(self):
        (self.repo / "lib/src/fixture.py").write_text("VALUE = 99\n")
        with self.assertRaisesRegex(ConfigError, "uncommitted"):
            run(self.repo, "test", "lib")
        self.assertFalse((self.repo / "build/test/lib/host-tests.json").exists())

    def test_decisions_are_from_the_actual_host_plan(self):
        result, evidence = resolve_plan(self.repo, ["lib/src/fixture.py"])
        self.assertEqual({"include": [{"project": "lib"}], "without_host_tests": []}, result)
        self.assertEqual(result, evidence["plan"])
        self.assertEqual([
            {"subject": "project:cad", "selected": False, "reason": "ROOT_UNCHANGED"},
            {"subject": "project:lib", "selected": True, "reason": "ROOT_CHANGED"},
            {"subject": "project:lib:host-tests", "selected": True, "reason": "HOST_TESTS_SELECTED"},
            {"subject": "project:tool", "selected": False, "reason": "ROOT_UNCHANGED"},
        ], evidence["decisions"])
        self.assertEqual(hashlib.sha256(json.dumps(result, sort_keys=True,
            separators=(",", ":")).encode()).hexdigest(), evidence["plan_sha256"])
        self.assertGreaterEqual(evidence["elapsed_seconds"], 0)
        self.assertEqual(["lib"], [row["project"] for row in
                                   evidence["effective_configuration"]["evaluated_host_checks"]])

    def test_full_and_shared_selection_distinguish_missing_host_checks(self):
        for changed, reason in ((None, "FULL_REQUESTED"), (["ci.yml"], "SHARED_CHANGE")):
            with self.subTest(changed=changed):
                result, evidence = resolve_plan(self.repo, changed)
                self.assertEqual(["cad"], result["without_host_tests"])
                self.assertEqual(reason, evidence["decisions"][0]["reason"])
                self.assertEqual({"subject": "project:cad:host-tests", "selected": False,
                                  "reason": "HOST_TESTS_NOT_CONFIGURED"}, evidence["decisions"][1])

    def test_batch_continues_after_process_failure(self):
        for index, failure in enumerate((subprocess.CalledProcessError(1, ["python"]),
                                         FileNotFoundError("python"))):
            with self.subTest(failure=type(failure).__name__), \
                    patch("cad_reference_ci.runner.execute_python_tests", autospec=True,
                          side_effect=[failure, None]) as process:
                evidence = self.repo / f"host-plan-{index}.json"
                result = run_projects(self.repo, "test", evidence)
                self.assertEqual({"selected": ["lib", "tool"], "failed": ["lib"]}, result)
                self.assertEqual(["lib", "tool"], [call.kwargs["cwd"].name
                                                  for call in process.call_args_list])
                self.assertEqual(["cad"], json.loads(evidence.read_text())["plan"]["without_host_tests"])
                for project, status in (("lib", "failed"), ("tool", "passed")):
                    record = json.loads((self.repo / "build/test" / project / "host-tests.json").read_text())
                    self.assertEqual(status, record["status"])
                    self.assertEqual(self.git("rev-parse", "HEAD").strip(), record["source_sha"])

    def test_empty_selection_starts_no_process(self):
        with patch("cad_reference_ci.runner.execute_python_tests", autospec=True) as process:
            result = run_projects(self.repo, "test", self.repo / "plan.json", [])
        self.assertEqual({"selected": [], "failed": []}, result)
        process.assert_not_called()
        self.assertFalse((self.repo / "build").exists())

    def test_dirty_configuration_aborts_before_execution(self):
        (self.repo / "ci.yml").write_text((self.repo / "ci.yml").read_text() + "# dirty\n")
        with patch("cad_reference_ci.runner.execute_python_tests", autospec=True) as process:
            with self.assertRaisesRegex(ConfigError, "configuration has uncommitted changes"):
                run_projects(self.repo, "test", self.repo / "plan.json")
        process.assert_not_called()

    def test_single_root_uses_local_profile_and_output(self):
        root = self.repo / "lib"
        (root / ".gitignore").write_text("/build/\n")
        self.git("add", "lib/.gitignore")
        self.git("commit", "-qm", "Ignore generated output")
        # A standalone consumer does not read its enclosing configuration.
        (self.repo / "ci.yml").unlink()
        result = run_projects(root, "test", root / "build/host-plan.json")
        self.assertEqual({"selected": ["default"], "failed": []}, result)
        record = json.loads((root / "build/test/host-tests.json").read_text())
        self.assertEqual("default", record["project"])
        self.assertEqual("passed", record["status"])
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), record["source_sha"])
        self.assertFalse((root / "build/test/default").exists())

    def test_required_scope_is_independent_of_requested_tasks(self):
        self._declare_required_checks()
        (self.repo / "tool/build.yml").write_text(
            "schema: 1\nbranch: issue/work\ntasks: [build]\n")
        result = plan_host_checks(self.repo, branch="issue/work", scope="full", changed=[])
        self.assertEqual([{"project": "lib"}, {"project": "tool"}], result["include"])
        tool = next(row for row in result["decisions"] if row["project"] == "tool")
        self.assertEqual({
            "project": "tool", "host_tests": True, "affected": False,
            "impact_reason": "ROOT_UNCHANGED", "request_branch": "issue/work",
            "requested_tasks": ["build"], "request_status": "MATCHED_REQUEST",
            "required": True, "requested_host_test": False,
            "selected": True, "reason": "REQUIRED_FULL_SCOPE",
        }, tool)

    def test_required_scope_validates_all_enabled_owners(self):
        self._declare_required_checks()
        (self.repo / "tool/tests/test_fixture.py").unlink()
        with self.assertRaisesRegex(ConfigError, "configured host tests or source missing: tool"):
            plan_host_checks(self.repo, branch="issue/work", scope="affected",
                             changed=["lib/src/fixture.py"])

    def test_invalid_required_scope_and_declarations_rejected(self):
        with self.assertRaisesRegex(ConfigError, "explicit host_tests declaration required"):
            plan_host_checks(self.repo, branch="issue/work", scope="full")
        self._declare_required_checks()
        for kwargs in ({"scope": "unknown"}, {"branch": "../invalid"},
                       {"changed": "lib/src/fixture.py"}, {"changed": ["../outside.py"]}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ConfigError):
                plan_host_checks(self.repo, **({"branch": "issue/work", "scope": "full"} | kwargs))
        (self.repo / "lib/build.yml").write_text("schema: 1\nbranch: null\ntasks: [test]\n")
        with self.assertRaises(ConfigError):
            plan_host_checks(self.repo, branch="issue/work", scope="full")
        (self.repo / "lib/build.yml").write_text("schema: 1\ntasks: [test, test]\n")
        with self.assertRaisesRegex(ConfigError, "duplicate requested tasks"):
            plan_host_checks(self.repo, branch="issue/work", scope="full")

    def _declare_required_checks(self):
        for name, enabled in (("lib", "true"), ("tool", "true"), ("cad", "false")):
            with (self.repo / name / "ci.yml").open("a") as stream:
                stream.write(f"execution:\n  host_tests: {enabled}\n")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True)
