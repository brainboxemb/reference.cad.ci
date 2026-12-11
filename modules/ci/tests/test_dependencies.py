"""Verify stable ordering and rejection of invalid owner dependency data."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import consumer_checks, jobs, runner

from cad_reference_ci.dependencies import affected_selection, dependent_order, prerequisite_order
from cad_reference_ci.roots import ConfigError


class DependencyTests(unittest.TestCase):
    def test_declaration_priority_applies_when_prerequisites_are_ready(self):
        graph = {"last": ["first"], "first": [], "other": [],
                 "final": ["last", "other"]}
        self.assertEqual(("first", "last", "other", "final"),
                         prerequisite_order(graph, ["final"]))
        self.assertEqual(("first", "last", "other"),
                         prerequisite_order(graph, ["other", "last"]))
        self.assertEqual(("first", "last", "final"), dependent_order(graph, ["first"]))
        self.assertEqual(("other", "final"), dependent_order(graph, ["other"]))

    def test_affected_selection_preserves_direct_and_propagated_scope(self):
        graph = {"leaf": ["middle"], "local": [], "middle": ["base"], "base": []}
        self.assertEqual(("local", "base"), affected_selection(
            graph, ["base", "local"], propagate=[]))
        self.assertEqual(("leaf", "local", "middle", "base"), affected_selection(
            graph, ["local", "base"], propagate=["base"]))
        self.assertEqual(("leaf", "middle", "base"), affected_selection(graph, ["base"]))
        self.assertEqual(("base", "middle", "leaf"), prerequisite_order(graph, ["leaf"]))

    def test_disabled_nodes_are_not_added_or_used_as_implicit_impact_bridges(self):
        graph = {"base": [], "disabled": ["base"], "leaf": ["disabled"], "other": ["base"]}
        enabled = ["base", "leaf", "other"]
        self.assertEqual(("base", "other"), affected_selection(
            graph, ["base"], enabled=enabled))
        self.assertEqual(("base", "disabled", "other"), affected_selection(
            graph, ["base", "disabled"], propagate=["base"], enabled=enabled))
        self.assertEqual(("disabled", "leaf"), affected_selection(
            graph, ["disabled"], enabled=enabled))
        self.assertEqual(("disabled",), affected_selection(
            graph, ["disabled"], propagate=[], enabled=enabled))

    def test_affected_selection_rejects_invalid_owner_inputs(self):
        graph = {"a": [], "b": ["a"]}
        for options in ({"propagate": ["b"]}, {"propagate": ["a", "a"]},
                        {"propagate": ["missing"]}, {"enabled": "a"},
                        {"enabled": ["missing"]}, {"enabled": ["b", "b"]}):
            with self.subTest(options=options), self.assertRaises(ConfigError):
                affected_selection(graph, ["a"], **options)
        with self.assertRaises(ConfigError):
            affected_selection({"a": [], "b": ["missing"]}, ["a"], enabled=["a"])
        with self.assertRaises(ConfigError):
            affected_selection({"a": [], "b": ["b"]}, [], enabled=["a"])

    def test_empty_selection_and_empty_graph(self):
        self.assertEqual((), prerequisite_order({}, []))
        self.assertEqual((), dependent_order({}, []))
        self.assertEqual((), affected_selection({}, []))
        self.assertEqual((), affected_selection({"a": []}, [], enabled=[]))
        self.assertEqual((), prerequisite_order({"a": []}, []))
        self.assertEqual((), dependent_order({"a": []}, []))

    def test_reject_invalid_declarations_even_when_excluded(self):
        for graph in ({"a": [], "b": ["missing"]},
                      {"a": [], "b": ["b"]},
                      {"a": [], "b": ["c"], "c": ["b"]},
                      {"a": [], "b": ["a", "a"]},
                      {"a": [], "b": "a"},
                      {"a": [], "b": [None]},
                      {"a": [], "": []}):
            for operation in (prerequisite_order, dependent_order):
                with self.subTest(graph=graph, operation=operation.__name__):
                    with self.assertRaises(ConfigError):
                        operation(graph, ["a"])

    def test_unknown_or_invalid_selection_rejected(self):
        for selected in ("a", ["a", "a"], ["missing"], [1], None):
            for operation in (prerequisite_order, dependent_order):
                with self.subTest(selected=selected, operation=operation.__name__):
                    with self.assertRaises(ConfigError):
                        operation({"a": []}, selected)


class ConsumerDependencyExecutionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.root = self.directory / "source"
        self.root.mkdir()
        self._git("init", "-q")
        self._git("config", "user.name", "Fixture")
        self._git("config", "user.email", "fixture@example.invalid")
        for name in ("foundation", "middle", "leaf", "independent"):
            owner = self.root / name
            (owner / "src").mkdir(parents=True)
            (owner / "tests").mkdir()
            (owner / "src/example.py").write_text("value = 1\n", encoding="utf-8")
            (owner / "tests/test_example.py").write_text("# fixture\n", encoding="utf-8")
        self._git("add", ".")
        self._git("commit", "-qm", "Fixture")
        self.sha = self._git("rev-parse", "HEAD").strip()
        self.policy = {"target_sha": self.sha}

    def test_retained_dependency_order_is_independent_of_decision_order(self):
        for fail in (False, True):
            with self.subTest(fail=fail):
                plan = self._plan()
                output = self.directory / ("failure" if fail else "success")
                responses = [subprocess.CalledProcessError(1, ["python"]), None] if fail else [None] * 4
                with patch.object(runner, "execute_python_tests", autospec=True,
                                  side_effect=responses) as run:
                    result = consumer_checks.execute(self.root, plan, self.policy, output)
                expected_order = ["foundation", "independent"] if fail else [
                    "foundation", "middle", "leaf", "independent"]
                self.assertEqual(expected_order, [call.args[0].parent.name
                                                  for call in run.call_args_list])
                expected_status = ["blocked", "success", "blocked", "failure", "skipped"] if fail else [
                    "success", "success", "success", "success", "skipped"]
                self.assertEqual(["module:leaf", "module:independent", "module:middle",
                                  "module:foundation", "module:excluded"],
                                 [row["subject"] for row in result["checks"]])
                self.assertEqual(expected_status, [row["status"] for row in result["checks"]])
                self.assertEqual("failure" if fail else "success", result["conclusion"])
                if fail:
                    receipt = json.loads((output / "checks/module/leaf/result.json").read_text())
                    self.assertEqual("PREREQUISITE_FAILED", receipt["result_reason"])
                self.assertEqual(result, consumer_checks.verify_result(
                    self.root, plan, self.policy, output))

    def test_non_topological_order_and_excluded_prerequisite_rejected_before_work(self):
        for mode in ("order", "excluded"):
            with self.subTest(mode=mode):
                plan = self._plan()
                checks = plan["execution"]["checks"]
                if mode == "order":
                    checks[0], checks[2] = checks[2], checks[0]
                else:
                    checks[0]["requires"] = ["module:excluded"]
                output = self.directory / mode
                with patch.object(runner, "execute_python_tests", autospec=True) as run:
                    with self.assertRaises(ConfigError):
                        consumer_checks.execute(self.root, plan, self.policy, output)
                run.assert_not_called()
                self.assertFalse(output.exists())

    def _plan(self):
        decisions = [{"subject": f"module:{name}", "selected": name != "excluded",
                      "reason": "fixture"} for name in
                     ("leaf", "independent", "middle", "foundation", "excluded")]
        checks = [
            {"subject": f"module:{name}", "cwd": ".", "source": f"{name}/src",
             "tests": f"{name}/tests", "requires": [f"module:{item}" for item in required]}
            for name, required in (("foundation", ()), ("middle", ("foundation",)),
                                   ("leaf", ("middle",)), ("independent", ()))
        ]
        plan = {"source": {"checkout_sha": self.sha}, "configuration": {},
                "modules": {"decisions": decisions}, "host_checks": {"decisions": []},
                "execution": {"checks": checks, "dependencies": [],
                              "runtime": runner.runtime_identity(),
                              "timeouts": {"setup_seconds": 180, "check_seconds": 120}}}
        plan["plan_sha256"] = jobs.digest(plan)
        return plan

    def _git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True)
