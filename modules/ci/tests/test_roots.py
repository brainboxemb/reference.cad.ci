import tempfile
from pathlib import Path
import unittest

from cad_reference_ci.roots import ConfigError, load_roots


class RootTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        for name, profile in (("lib", "library"), ("cad", "catalog"), ("tool", "tool")):
            root = self.repo / name
            root.mkdir()
            (root / "ci.yml").write_text(
                f"schema: 1\nprofile: {profile}\nroots:\n  source: src\n")
            (root / "build.yml").write_text("schema: 1\ntasks: [test]\n")
        self.config("    lib: lib\n    cad: cad\n    tool: tool\n")

    def test_multi_root_discovery(self):
        roots = load_roots(self.repo)
        self.assertTrue(roots.multi)
        self.assertEqual(["cad", "lib", "tool"], [p.id for p in roots.projects])
        self.assertEqual(["catalog", "library", "tool"], [p.profile for p in roots.projects])

    def test_project_change_selection(self):
        roots = load_roots(self.repo)
        self.assertEqual(["lib"], [p.id for p in roots.affected(["lib/src/a.py"])])
        self.assertEqual(["cad", "tool"], [p.id for p in roots.affected(
            ["cad/models/box.py", "tool/src/main.py"])])
        self.assertEqual((), roots.affected([]))

    def test_shared_changes_select_all(self):
        roots = load_roots(self.repo)
        for path in ("ci.yml", "modules/ci/src/x.py", ".github/workflows/ci.yml",
                     "docs/architecture.md", "library/file.py"):
            with self.subTest(path=path):
                self.assertEqual(roots.projects, roots.affected(["lib/src/a.py", path]))

    def test_output_scope_and_project_isolation(self):
        roots = load_roots(self.repo)
        outputs = {str(roots.output_path(scope, p.id))
                   for scope in ("main", "test", "dev", "exp") for p in roots.projects}
        self.assertEqual(12, len(outputs))
        self.assertIn("build/test/lib", outputs)
        with self.assertRaises(ConfigError):
            roots.output_path("invalid", "lib")
        with self.assertRaises(ConfigError):
            roots.output_path("test", "missing")

    def test_single_root_compatibility(self):
        self.config()
        roots = load_roots(self.repo)
        self.assertFalse(roots.multi)
        self.assertEqual(".", str(roots.projects[0].path))
        self.assertEqual("build/dev", str(roots.output_path("dev", "default")))
        self.assertEqual(roots.projects, roots.affected(["src/example.py"]))
        self.assertEqual(((), {"default": "ROOT_UNCHANGED"}), roots.selection([]))

    def test_explicit_single_root_profile(self):
        consumer = self.repo / "lib"
        roots = load_roots(consumer)
        self.assertFalse(roots.multi)
        self.assertEqual(("default", ".", "library"),
                         (roots.projects[0].id, str(roots.projects[0].path),
                          roots.projects[0].profile))
        self.assertEqual("build/test", str(roots.output_path("test", "default")))
        self.assertEqual(((), {"default": "ROOT_UNCHANGED"}), roots.selection([]))
        (consumer / "build.yml").write_text("schema: 1\ntasks: []\n")
        with self.assertRaises(ConfigError):
            load_roots(consumer)

    def test_invalid_and_overlapping_roots(self):
        for mapping in ("    lib: ../outside\n", "    lib: /absolute\n",
                        "    lib: .\n", "    lib: modules\n",
                        "    lib: lib\n    duplicate: lib/sub\n",
                        "    lib: lib\n    duplicate: LIB\n",
                        "    lib: .github/workflows\n", "    lib: missing\n"):
            with self.subTest(mapping=mapping):
                self.config(mapping)
                with self.assertRaises(ConfigError):
                    load_roots(self.repo)

    def test_local_repository_policy_rejected(self):
        with (self.repo / "lib/ci.yml").open("a") as stream:
            stream.write("branches:\n  stable: other\n")
        with self.assertRaises(ConfigError):
            load_roots(self.repo)

    def test_local_escape_rejected(self):
        (self.repo / "lib/ci.yml").write_text(
            "schema: 1\nprofile: library\nroots:\n  source: ../tool\n")
        with self.assertRaises(ConfigError):
            load_roots(self.repo)

    def test_symlink_project_rejected(self):
        try:
            (self.repo / "alias").symlink_to(self.repo / "lib", target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.config("    lib: alias\n")
        with self.assertRaises(ConfigError):
            load_roots(self.repo)

    def config(self, projects=None):
        data = "schema: 1\nroots:\n  modules: modules\n  output: build\n"
        if projects is not None:
            data += "  projects:\n" + projects
        (self.repo / "ci.yml").write_text(data)
