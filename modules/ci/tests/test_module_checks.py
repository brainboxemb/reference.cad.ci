"""Qualify discovery and execution without a hard-coded module inventory."""

import tempfile
import os
import subprocess
import sys
import json
from pathlib import Path
from unittest.mock import patch
import unittest

from cad_reference_ci.items import discover_modules, matching_modules, select, select_affected
from cad_reference_ci.module_checks import plan
from cad_reference_ci.ci import plan_modules, run_modules
from cad_reference_ci.roots import ConfigError, load_roots
from cad_reference_ci.runner import execute, execute_python_tests, install_dependencies, selected_dependencies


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

    def test_runner_forwards_watchdog_to_setup_and_test_subprocess(self):
        module = self.repo / "shared/a"
        with patch("cad_reference_ci.runner.subprocess.run") as run:
            install_dependencies(("PyYAML==6.0.2",), timeout=180)
            execute_python_tests(module / "src", module / "tests", timeout=120)
        self.assertEqual([180, 120], [call.kwargs["timeout"] for call in run.call_args_list])

    def test_real_test_subprocess_timeout(self):
        module = self.repo / "shared/a"
        (module / "tests/test_slow.py").write_text(
            "import time\nimport unittest\n"
            "class Slow(unittest.TestCase):\n"
            "    def test_slow(self):\n        time.sleep(10)\n",
            encoding="utf-8")
        with self.assertRaises(subprocess.TimeoutExpired):
            execute_python_tests(module / "src", module / "tests", timeout=0.1)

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

    def test_owner_watch_union_and_empty_selection(self):
        for name in ("a", "b"):
            with (self.repo / "shared" / name / "ci.yml").open("a") as stream:
                stream.write("watch: [shared-hook.yml]\n")
        with patch("cad_reference_ci.runner.execute_python_tests") as run:
            direct = plan_modules(self.repo, ["shared/a/src/a.py"])
            watched = plan_modules(self.repo, ["shared-hook.yml"])
            mixed = plan_modules(self.repo, ["shared-hook.yml", "shared/a/src/a.py"])
            empty = plan_modules(self.repo, [])
            full = plan_modules(self.repo)
            run.assert_not_called()
        self.assertEqual([{"module": "a"}], direct["include"])
        self.assertEqual(["MODULE_CHANGED", "MODULE_UNCHANGED"],
                         [d["reason"] for d in direct["decisions"]])
        self.assertEqual([{"module": "a"}, {"module": "b"}], watched["include"])
        self.assertEqual(["WATCH_MATCH"] * 2, [d["reason"] for d in watched["decisions"]])
        self.assertEqual(["MODULE_CHANGED", "WATCH_MATCH"],
                         [d["reason"] for d in mixed["decisions"]])
        self.assertEqual([], empty["include"])
        self.assertEqual(["MODULE_UNCHANGED"] * 2, [d["reason"] for d in empty["decisions"]])
        self.assertEqual(["FULL_REQUESTED"] * 2, [d["reason"] for d in full["decisions"]])

    def test_full_impact_and_unowned_changes_expand_selection(self):
        with (self.repo / "shared/a/ci.yml").open("a") as stream:
            stream.write("impact: full\n")
        for paths, reason in ((["shared/a/tests/test_a.py"], "FULL_IMPACT"),
                              (["unknown.py", "shared/a/src/a.py"], "UNOWNED_CHANGE")):
            with self.subTest(paths=paths):
                result = plan_modules(self.repo, paths)
                self.assertEqual([{"module": "a"}, {"module": "b"}], result["include"])
                self.assertEqual([reason] * 2, [d["reason"] for d in result["decisions"]])

    def test_invalid_module_watch_and_change_paths_rejected(self):
        for changed in ("shared/a/src/a.py", ["../outside.py"], ["/absolute.py"]):
            with self.subTest(changed=changed), self.assertRaises(ConfigError):
                plan_modules(self.repo, changed)
        with (self.repo / "shared/a/ci.yml").open("a") as stream:
            stream.write("watch: [../outside/**]\n")
        with self.assertRaises(ConfigError):
            plan_modules(self.repo, [])

    def test_direct_watch_matching_does_not_expand_full_impact(self):
        with (self.repo / "shared/a/ci.yml").open("a") as stream:
            stream.write("impact: full\nwatch: [common/**]\n")
        with (self.repo / "shared/b/ci.yml").open("a") as stream:
            stream.write("watch: [common/**]\n")
        modules = discover_modules(self.repo, load_roots(self.repo))
        self.assertEqual((modules[0],), matching_modules(modules, "shared/a/tests/test_a.py"))
        self.assertEqual(modules, matching_modules(modules, "common/nested/file.py"))
        self.assertEqual((), matching_modules(modules, "Common/file.py"))
        self.assertEqual((), matching_modules(modules, "unknown.py"))
        for path in (None, "", "../outside", "/absolute", "common//file.py"):
            with self.subTest(path=path), self.assertRaises(ConfigError):
                matching_modules(modules, path)

    def test_explicit_known_product_paths_do_not_hide_watches(self):
        with (self.repo / "shared/b/ci.yml").open("a") as stream:
            stream.write("watch: [product/src.py]\n")
        modules = discover_modules(self.repo, load_roots(self.repo))
        selected, reasons = select_affected(modules, ["product/src.py"],
                                            product_owned=["product/src.py"])
        self.assertEqual(["b"], [item.id for item in selected])
        self.assertEqual({"a": "MODULE_UNCHANGED", "b": "WATCH_MATCH"}, reasons)
        selected, reasons = select_affected(modules, ["product/other.py"],
                                            product_owned=["product/other.py"])
        self.assertEqual((), selected)
        self.assertEqual({"a": "MODULE_UNCHANGED", "b": "MODULE_UNCHANGED"}, reasons)
        with self.assertRaises(ConfigError):
            select_affected(modules, [], product_owned=["product/src.py"])

    def module(self, name, item_id=None):
        root = self.repo / "shared" / name
        root.mkdir(parents=True)
        (root / "src").mkdir()
        (root / "tests").mkdir()
        (root / "ci.yml").write_text(f"schema: 1\nid: {item_id or name}\nkind: python\n")
        (root / "pyproject.toml").write_text('[project]\ndependencies = ["PyYAML==6.0.2"]\n')
        return root
