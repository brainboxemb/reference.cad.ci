"""Test resolved Jobs with real source unittest subprocesses."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci.jobs import execute_job, execute_task, matrix, resolve, verify
from cad_reference_ci.roots import ConfigError


class JobTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        def git(*args):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                           capture_output=True)
        self.git = git
        git("init", "-q")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        for path, content in {
            "ci.yml": "schema: 1\nroots:\n  projects:\n    minimal: roots/minimal\n",
            "roots/minimal/ci.yml": "schema: 1\nprofile: library\nroots:\n  source: src\n  tests: tests\n",
            "roots/minimal/build.yml": "schema: 1\ntasks: [job]\n",
            "roots/minimal/src/__init__.py": "",
            "roots/minimal/tests/test_pass.py": "import unittest\nclass Test(unittest.TestCase):\n def test_value(self): self.assertEqual(1, 1)\n",
            "roots/minimal/tests/test_fail.py": "import unittest\nclass Test(unittest.TestCase):\n def test_value(self): self.assertEqual(1, 2)\n",
        }.items():
            f = self.repo / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(content)
        git("add", ".")
        git("commit", "-qm", "Fixture")
        self.request = [{"id": "a", "task": "pass", "selected": True},
                        {"id": "b", "task": "fail", "selected": True},
                        {"id": "c", "task": "fail", "selected": False}]

    def test_exact_plan_and_independent_matrix(self):
        job = self.plan()
        self.assertEqual(job, self.plan())
        self.assertEqual(job, verify(self.repo, job))
        self.assertEqual([{"task_id": "a", "selected": True},
                          {"task_id": "b", "selected": True},
                          {"task_id": "c", "selected": False}], matrix(job)["include"])
        self.assertFalse(job["execution"]["fail_fast"])
        self.assertEqual({"ci.yml", "roots/minimal/ci.yml", "roots/minimal/build.yml"},
                         set(job["configuration"]))
        self.assertEqual(["test_pass.py", "test_fail.py", "test_fail.py"],
                         [task["test"] for task in job["tasks"]])

    def test_real_success_failure_and_skip(self):
        job = self.plan()
        for task, status, code in (("a", "success", 0), ("b", "failure", 1), ("c", "skipped", 0)):
            output = self.repo / "results" / (task + ".json")
            self.assertEqual(code, execute_task(self.repo, job, task, output))
            record = json.loads(output.read_text())
            self.assertEqual(status, record["status"])
            self.assertEqual(job["plan_sha256"], record["plan_sha256"])
            self.assertEqual(job["source_sha"], record["source_sha"])
            self.assertGreaterEqual(record["elapsed_seconds"], 0)

    def test_invalid_requests(self):
        for req in ([], self.request + self.request,
                    [{"id": "../a", "task": "pass", "selected": True}],
                    [{"id": "a", "task": "missing", "selected": True}],
                    [{"id": "a", "task": "pass", "selected": "true"}],
                    [{"id": "a", "task": "pass", "selected": True, "command": "echo x"}]):
            with self.subTest(req=req), self.assertRaises(ConfigError):
                self.plan(req)

    def test_modified_plan_and_source_rejected(self):
        job = self.plan()
        changed = copy.deepcopy(job)
        changed["tasks"][0]["test"] = "test_fail.py"
        with self.assertRaises(ConfigError):
            verify(self.repo, changed)
        self.git("commit", "--allow-empty", "-qm", "Advance")
        with self.assertRaises(ConfigError):
            verify(self.repo, job)

    def test_dirty_configuration_and_existing_receipt_rejected(self):
        job = self.plan()
        output = self.repo / "result.json"
        output.write_text("existing")
        with self.assertRaises(ConfigError):
            execute_task(self.repo, job, "a", output)
        self.assertEqual("existing", output.read_text())
        (self.repo / "roots/minimal/build.yml").write_text("schema: 1\ntasks: [test]\n# changed\n")
        with self.assertRaises(ConfigError):
            verify(self.repo, job)

    def test_direct_test_selection_rejects_paths_and_non_test_names(self):
        for task in ("../pass", "pass.py", "pass-other", "missing"):
            with self.subTest(task=task), self.assertRaises(ConfigError):
                self.plan([{"id": "a", "task": task, "selected": True}])

    def test_test_selection_rejects_symlink_outside_tests_root(self):
        (self.repo / "roots/minimal/src/test_escape.py").write_text("raise RuntimeError('not a test')")
        (self.repo / "roots/minimal/tests/test_escape.py").symlink_to("../src/test_escape.py")
        self.git("add", ".")
        self.git("commit", "-qm", "Out-of-root test")
        with self.assertRaises(ConfigError):
            self.plan([{"id": "a", "task": "escape", "selected": True}])

    def test_batch_keeps_failure_and_skips_on_same_runner(self):
        for scheduler in ("local", "local-parallel"):
            with self.subTest(scheduler=scheduler):
                job = resolve(self.repo, "minimal", "example", self.request, scheduler=scheduler)
                output = self.repo / scheduler
                result = execute_job(self.repo, job, output)
                self.assertEqual("failure", result["conclusion"])
                self.assertGreaterEqual(result["elapsed_seconds"], 0)
                self.assertEqual(["success", "failure", "skipped"], [
                    json.loads((output / ident / "task-result.json").read_text())["status"]
                    for ident in ("a", "b", "c")])
                with self.assertRaises(ConfigError):
                    execute_job(self.repo, job, output)

    def test_process_start_failure_does_not_skip_other_tasks(self):
        requested = [{"id": name, "task": "pass", "selected": True} for name in ("a", "b", "c")]
        job = self.plan(requested)
        out = self.repo / "process-error"
        with patch("cad_reference_ci.runner.execute_python_tests", autospec=True,
                   side_effect=[None, FileNotFoundError("python"), None]) as run:
            result = execute_job(self.repo, job, out)
        self.assertEqual(3, run.call_count)
        self.assertEqual("failure", result["conclusion"])
        self.assertEqual([0, 1, 0], [json.loads(
            (out / ident / "task-result.json").read_text())["exit_code"]
            for ident in ("a", "b", "c")])

    def test_standalone_consumer_root_uses_no_parent_configuration(self):
        root = self.repo / "roots/minimal"
        (self.repo / "ci.yml").unlink()
        job = resolve(root, "minimal", "example", self.request)
        self.assertEqual({"root": ".", "source": "src", "tests": "tests"}, job["owner"])
        self.assertEqual({"ci.yml", "build.yml"}, set(job["configuration"]))
        self.assertEqual("failure", execute_job(root, job, self.repo / "standalone-results")["conclusion"])
        self.assertEqual(job, verify(root, job))

    def plan(self, requested=None):
        return resolve(self.repo, "minimal", "example", self.request if requested is None else requested)
