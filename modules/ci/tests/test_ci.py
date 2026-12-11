"""Verify the top-level CI entrypoint without starting external processes."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import ci
from cad_reference_ci.roots import ConfigError


class CIRunnerTests(unittest.TestCase):
    def test_runner_uses_real_module_interfaces(self):
        request = {"action": "test", "scheduler": "local", "tasks": [
            {"id": "check", "task": "consumer", "selected": True}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "out"
            with patch.object(ci.jobs, "resolve", autospec=True) as resolve, \
                    patch.object(ci.jobs, "write_new", autospec=True) as write, \
                    patch.object(ci.jobs, "execute_job", autospec=True) as execute:
                resolve.return_value = {"id": "example"}
                execute.return_value = {"conclusion": "failure", "elapsed_seconds": 0.1}
                result = ci.run_job(root, "minimal", "example", request, output)
                resolve.assert_called_once_with(root.resolve(), "minimal", "example",
                                                request["tasks"], scheduler="local")
                write.assert_called_once_with(output.resolve() / "job.json", resolve.return_value)
                execute.assert_called_once_with(root.resolve(), resolve.return_value,
                                                output.resolve() / "results")
                self.assertEqual("failure", result["conclusion"])
                self.assertEqual(resolve.return_value, result["plan"])

    def test_invalid_action_and_scheduler_never_start_modules(self):
        for action, scheduler in (("build", "local"), ("test", "github-matrix")):
            with self.subTest(action=action, scheduler=scheduler), \
                    patch.object(ci.jobs, "resolve", autospec=True) as resolve:
                with self.assertRaises(ConfigError):
                    ci.run_job(".", "minimal", "example",
                               {"action": action, "scheduler": scheduler, "tasks": []}, "out")
                resolve.assert_not_called()
