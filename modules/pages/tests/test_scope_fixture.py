"""Check the real generated fixture, not source templates."""
import os
from pathlib import Path
import unittest


class ScopeFixtureTests(unittest.TestCase):
    def test_routes_and_scope(self):
        scope = os.environ["CAD_SCOPE"]
        root = Path(os.environ["CAD_SITE"])
        prefix = "/reference.cad.ci/" + ("" if scope == "main" else scope + "/")
        for route in ("", "docs/", "examples/", "verification/"):
            with self.subTest(route=route):
                page = (root / route / "index.html").read_text(encoding="utf-8")
                self.assertIn(f'data-cad-scope="{scope}"', page)
                self.assertIn("unpublished reference fixture", page)
        home = (root / "index.html").read_text(encoding="utf-8")
        for route in ("docs/", "examples/", "verification/"):
            self.assertIn(f'href="{prefix}{route}"', home)
