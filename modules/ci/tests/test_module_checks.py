"""Qualify discovery and execution without a hard-coded module inventory."""

import tempfile
import os
import subprocess
import sys
import json
from pathlib import Path
from unittest.mock import patch
import unittest

from cad_reference_ci.items import discover_modules, select
from cad_reference_ci.module_checks import plan
from cad_reference_ci.ci import run_modules
from cad_reference_ci.roots import ConfigError, load_roots
from cad_reference_ci.runner import execute, selected_dependencies


class ModuleChecks(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        (self.repo / "ci.yml").write_text("schema: 1\nroots:\n  modules: shared\n  output: build\n")
        for name in ("b", "a"):
            self.module(name)

    def test_discovery_is_ordered_and_new_modules_need_no_workflow_edit(self):
        self.assertEqual({"include": [{"module": "a"}, {"module": "b"}]}, plan(self.repo))
        self.module("c")
        self.assertEqual({"include": [{"module": "a"}, {"module": "b"}, {"module": "c"}]},
                         plan(self.repo))

    def test_duplicate_module_id_rejected(self):
        self.module("c", "a")
        with self.assertRaises(ConfigError):
            plan(self.repo)

    def test_selected_module_uses_local_source_and_existing_runner(self):
        modules = discover_modules(self.repo, load_roots(self.repo))
        self.assertEqual(("PyYAML==6.0.2",), selected_dependencies(modules))
        with patch("cad_reference_ci.runner.subprocess.run") as run:
            execute(select(modules, ("b",)))
        self.assertEqual(2, run.call_count)
        test = run.call_args_list[-1]
        self.assertIn(str(self.repo / "shared/b/tests"), test.args[0])
        self.assertTrue(test.kwargs["env"]["PYTHONPATH"].startswith(
            str(self.repo / "shared/b/src")))
        with self.assertRaises(ConfigError):
            select(modules, ("missing",))

    def test_top_level_runner_continues_after_module_failure(self):
        self.module("c")
        for failure in (subprocess.CalledProcessError(1, ["python"]), FileNotFoundError("python")):
            with self.subTest(failure=type(failure).__name__), \
                    patch("cad_reference_ci.runner.install_dependencies", autospec=True) as install, \
                    patch("cad_reference_ci.runner.execute_python_tests", autospec=True,
                          side_effect=[None, failure, None]) as run:
                with self.assertRaises(type(failure)):
                    run_modules(self.repo)
                install.assert_called_once_with(("PyYAML==6.0.2",))
                self.assertEqual(["a", "b", "c"], [call.args[0].parent.name
                                                   for call in run.call_args_list])

    def test_symlink_module_is_rejected(self):
        try:
            (self.repo / "shared" / "alias").symlink_to(
                self.repo / "shared" / "a", target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ConfigError):
            plan(self.repo)

    def test_cli_accepts_relative_repository_from_workspace(self):
        source = Path(__file__).resolve().parents[1] / "src"
        env = dict(os.environ, PYTHONPATH=str(source))
        result = subprocess.check_output(
            [sys.executable, "-m", "cad_reference_ci.module_checks", "plan"],
            cwd=self.repo, env=env, text=True,
        )
        self.assertEqual({"include": [{"module": "a"}, {"module": "b"}]},
                         json.loads(result))

    def module(self, name, item_id=None):
        root = self.repo / "shared" / name
        root.mkdir(parents=True)
        (root / "src").mkdir()
        (root / "tests").mkdir()
        (root / "ci.yml").write_text(f"schema: 1\nid: {item_id or name}\nkind: python\n")
        (root / "pyproject.toml").write_text('[project]\ndependencies = ["PyYAML==6.0.2"]\n')
        return root
