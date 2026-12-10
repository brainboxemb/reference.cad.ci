"""Ensure the explicit snapshot includes the executable module inventory."""
import json
from pathlib import Path, PurePosixPath
import subprocess
import unittest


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
