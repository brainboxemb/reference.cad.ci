"""Ensure the explicit snapshot includes the executable module inventory."""
import json
from pathlib import Path, PurePosixPath
import subprocess
import unittest

import yaml


class DistributionSelectionTests(unittest.TestCase):
    def test_tracked_module_sources_and_tests_are_selected(self):
        selection = json.loads(Path("distribution/selection.json").read_text())
        tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "modules"])
        paths = []
        for raw in tracked.decode("utf-8").split("\0"):
            path = PurePosixPath(raw)
            if (len(path.parts) >= 4 and path.parts[0] == "modules"
                    and path.parts[2] in ("src", "tests") and path.suffix == ".py"):
                paths.append(path.as_posix())
        self.assertTrue(paths)
        missing = [path for path in sorted(paths) if selection.get(path) != path]
        self.assertEqual([], missing, "Tracked executable files missing from snapshot selection")

    def test_distributed_ci_triggers_pr_scope_transitions(self):
        workflow = yaml.load(Path("workflows/ci.yml").read_text(encoding="utf-8"),
                             Loader=yaml.BaseLoader)
        self.assertEqual(["main", "dev", "exp"], workflow["on"]["pull_request"]["branches"])
        self.assertEqual(["opened", "synchronize", "reopened", "ready_for_review",
                          "converted_to_draft"], workflow["on"]["pull_request"]["types"])
        self.assertNotIn("pull_request_target", workflow["on"])
        self.assertEqual({"contents": "read"}, workflow["permissions"])
        self.assertEqual("ci-${{ github.ref }}", workflow["concurrency"]["group"])
        self.assertEqual("true", workflow["concurrency"]["cancel-in-progress"])
