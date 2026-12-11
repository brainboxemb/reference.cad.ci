"""Verify the shared action-scoped runner input selection."""

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import runner
from cad_reference_ci.roots import ConfigError


class RunnerInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "ci.yml").write_bytes(b"policy\n")
        (self.root / "Cargo.lock").write_bytes(b"lock\n")
        self.config = {
            "actions": {"plan": {}, "rust": {}, "gui": {}},
            "toolchain": {"rust": "1.99.1"},
            "runner": {
                "rust_actions": ["rust"],
                "cache_inputs": ["ci.yml", "Cargo.lock"],
                "input_caches": [
                    {"actions": ["rust"], "paths": [".cache/source", ".cache/common"]},
                    {"actions": ["gui"], "paths": [".cache/common", ".cache/gui"]},
                ],
                "rust_workspaces": [
                    {"actions": ["gui"], "paths": [". -> target", "ui -> target"]},
                ],
                "linux_packages": [
                    {"actions": ["rust"], "packages": ["libffi-dev"]},
                    {"actions": ["gui"], "packages": ["libffi-dev", "xvfb"]},
                ],
                "evidence_paths": ["build/", "!build/preview/**"],
                "artifact": {"actions": ["gui"], "paths": ["build/preview/"],
                             "name": "preview"},
            },
        }

    def test_action_scoped_selection_and_legacy_key(self):
        with patch.object(runner.subprocess, "run") as process:
            actual = runner.plan_rust_inputs(self.root, self.config, ["gui", "rust"])
            process.assert_not_called()
        key = hashlib.sha256(b"ci.yml\0policy\nCargo.lock\0lock\n").hexdigest()
        self.assertEqual({
            "rust_enabled": True, "rust": "1.99.1", "input_key": key,
            "cache_paths": [".cache/source", ".cache/common", ".cache/gui"],
            "rust_workspaces": [". -> target", "ui -> target"],
            "linux_packages": ["libffi-dev", "xvfb"],
            "evidence_paths": ["build/", "!build/preview/**"],
            "artifact_paths": ["build/preview/"], "artifact_name": "preview",
        }, actual)
        plan = runner.plan_rust_inputs(self.root, self.config, ["plan"])
        self.assertFalse(plan["rust_enabled"])
        self.assertEqual(key, plan["input_key"])
        for field in ("cache_paths", "linux_packages", "artifact_paths"):
            self.assertEqual([], plan[field])
        self.assertEqual([". -> target"], plan["rust_workspaces"])

    def test_input_key_changes_for_bytes_and_declared_order(self):
        baseline = runner.plan_rust_inputs(self.root, self.config, ["rust"])["input_key"]
        self.assertEqual(baseline, runner.plan_rust_inputs(
            self.root, self.config, ["gui"])["input_key"])
        reversed_config = copy.deepcopy(self.config)
        reversed_config["runner"]["cache_inputs"].reverse()
        self.assertNotEqual(baseline, runner.plan_rust_inputs(
            self.root, reversed_config, ["rust"])["input_key"])
        (self.root / "Cargo.lock").write_bytes(b"changed")
        self.assertNotEqual(baseline, runner.plan_rust_inputs(
            self.root, self.config, ["rust"])["input_key"])

    def test_invalid_inputs_reject_without_process(self):
        with patch.object(runner.subprocess, "run") as process:
            for names in (["missing"], ["rust", "rust"], "rust"):
                with self.subTest(names=names), self.assertRaises(ConfigError):
                    runner.plan_rust_inputs(self.root, self.config, names)
            for path in ("missing", "../outside", "/absolute"):
                config = copy.deepcopy(self.config)
                config["runner"]["cache_inputs"] = [path]
                with self.subTest(path=path), self.assertRaises(ConfigError):
                    runner.plan_rust_inputs(self.root, config, ["plan"])
            config = copy.deepcopy(self.config)
            config["runner"]["input_caches"][1]["actions"] = ["unknown"]
            with self.assertRaises(ConfigError):
                runner.plan_rust_inputs(self.root, config, ["plan"])
            process.assert_not_called()

    def test_default_optional_groups_and_artifact(self):
        config = copy.deepcopy(self.config)
        for key in ("cache_inputs", "input_caches", "rust_workspaces",
                    "linux_packages", "artifact"):
            del config["runner"][key]
        actual = runner.plan_rust_inputs(self.root, config, ["plan"])
        self.assertEqual(hashlib.sha256(b"").hexdigest(), actual["input_key"])
        self.assertEqual("build", actual["artifact_name"])
        self.assertEqual([], actual["artifact_paths"])


    def test_shared_cache_uses_existing_key_encoding_and_optional_identity_file(self):
        config = copy.deepcopy(self.config)
        config["runner"]["shared_input_cache"] = {
            "name": "shared-v1", "actions": ["rust"], "paths": [".cache/shared"],
            "identity": ["toolchain.rust"], "identity_files": ["Cargo.lock"],
        }
        expected = {"name": "shared-v1", "paths": [".cache/shared"],
                    "identity": {"toolchain.rust": "1.99.1"},
                    "files": {"Cargo.lock": hashlib.sha256(b"lock\n").hexdigest()}}
        key = hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
        with patch.object(runner.subprocess, "run") as process:
            self.assertEqual((key, [".cache/shared"]),
                             runner.plan_shared_input_cache(self.root, config, ["rust"], []))
            self.assertEqual((key, [".cache/shared"]), runner.plan_shared_input_cache(
                self.root, config, ["gui", "rust"], [".cache/ordinary"]))
            (self.root / "Cargo.lock").unlink()
            self.assertEqual(("", []), runner.plan_shared_input_cache(
                self.root, config, ["gui"], []))
            with self.assertRaises(ConfigError):
                runner.plan_shared_input_cache(self.root, config, ["rust"], [])
            process.assert_not_called()

    def test_invalid_shared_cache_declarations_reject(self):
        config = copy.deepcopy(self.config)
        original = {"name": "shared-v1", "actions": ["rust"], "paths": [".cache/shared"],
                    "identity": ["toolchain.rust"]}
        for changes, ordinary in (
                ({"paths": []}, []), ({"paths": [".cache"]}, []),
                ({"paths": [".cache/shared", ".cache/shared"]}, []),
                ({"paths": [".cache/*"]}, []), ({"paths": ["../outside"]}, []),
                ({"identity": []}, []), ({"identity": ["toolchain.missing"]}, []),
                ({"identity": ["toolchain"]}, []), ({"actions": ["missing"]}, []),
                ({}, [".cache"]), ({}, [".cache/shared/child"]),
                ({}, [".cache/shared"]), ({"identity_files": ["../outside"]}, [])):
            with self.subTest(changes=changes, ordinary=ordinary):
                config["runner"]["shared_input_cache"] = {**original, **changes}
                with self.assertRaises(ConfigError):
                    runner.plan_shared_input_cache(self.root, config, ["rust"], ordinary)
        config["runner"]["shared_input_cache"] = original
        with self.assertRaises(ConfigError):
            runner.plan_shared_input_cache(self.root, config, ["rust", "rust"], [])
        del config["runner"]["shared_input_cache"]
        self.assertEqual(("", []), runner.plan_shared_input_cache(self.root, config, ["rust"], []))
