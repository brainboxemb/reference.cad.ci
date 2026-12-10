"""Verify the reference-only boundary and independent module discovery."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("local_ci", ROOT / "_local_root/modules/ci/src/ci.py")
local_ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local_ci)


class LocalTests(unittest.TestCase):
    def test_discovery_does_not_need_distributed_ci_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_local_root").mkdir()
            (root / "_local_root/ci.yml").write_text("schema: 1\nmodules_root: modules\n")
            for name in ("b", "a"):
                module = root / "modules" / name
                (module / "src").mkdir(parents=True)
                (module / "tests").mkdir()
                (module / "tests/test_fixture.py").write_text("")
                (module / "pyproject.toml").write_text("[project]\nname = 'fixture'\n")
            self.assertEqual(["a", "b"], list(local_ci.discover(root)))

    def test_distribution_never_uses_local_workflows_or_tools(self):
        selection = json.loads((ROOT / "distribution/selection.json").read_text())
        self.assertIsInstance(selection, dict)
        for target, source in selection.items():
            self.assertFalse(source.startswith(("_local_root/", ".github/workflows/")))
            self.assertFalse(target.startswith("_local_root/"))
            self.assertTrue((ROOT / source).is_file())
            if target.startswith(".github/workflows/"):
                self.assertEqual("workflows/" + Path(target).name, source)
        self.assertNotEqual((ROOT / ".github/workflows/ci.yml").read_bytes(),
                            (ROOT / "workflows/ci.yml").read_bytes())

    def test_missing_module_tests_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_local_root").mkdir()
            (root / "_local_root/ci.yml").write_text("schema: 1\nmodules_root: modules\n")
            module = root / "modules/incomplete"
            module.mkdir(parents=True)
            (module / "pyproject.toml").write_text("[project]\n")
            with self.assertRaises(ValueError):
                local_ci.discover(root)

    def test_reference_checks_use_one_runner(self):
        import yaml
        workflow = yaml.load((ROOT / ".github/workflows/ci.yml").read_text(), Loader=yaml.BaseLoader)
        self.assertEqual({"tests"}, set(workflow["jobs"]))
        job = workflow["jobs"]["tests"]
        self.assertNotIn("needs", job)
        self.assertNotIn("strategy", job)
        self.assertEqual(1, sum("_local_root/modules/ci/src/ci.py test-all" in step.get("run", "") for step in job["steps"]))

    def test_module_dependencies_are_deduplicated(self):
        self.assertEqual(["PyYAML==6.0.2"],
                         local_ci.dependencies(local_ci.discover(ROOT).values()))
