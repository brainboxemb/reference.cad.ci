"""Unit Tests for exact source comparison and invalid Git responses."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import changes
from cad_reference_ci.roots import ConfigError


class ChangeEvidenceTests(unittest.TestCase):
    def test_invalid_changed_path_inventory(self):
        for output in (b"partial.py", b"../outside.py\0", b"\xff\0",
                       b"\0", b"/absolute.py\0"):
            with self.subTest(output=output), self.assertRaises(ConfigError):
                changes._paths(output)

    def test_nul_separated_paths_preserve_spaces_and_order(self):
        self.assertEqual(["a file.py", "docs/note.md", "z.py"],
                         changes._paths(b"z.py\0a file.py\0docs/note.md\0"))
        self.assertEqual([], changes._paths(b""))

    def test_raw_change_inventory_rejects_malformed_records(self):
        header = b":100644 100755 " + b"a" * 40 + b" " + b"b" * 40 + b" M\0"
        self.assertEqual([{"path": "a file.md", "status": "M", "old_mode": "100644",
                           "new_mode": "100755"}], changes._raw_entries(header + b"a file.md\0"))
        for raw in (header, header + b"../outside\0", header + b"bad",
                    header + b"a\0" + header + b"a\0",
                    header.replace(b" M\0", b" R100\0") + b"a\0",
                    header.replace(b"100755", b"000000") + b"a\0"):
            with self.subTest(raw=raw), self.assertRaises(ConfigError):
                changes._raw_entries(raw)

    def test_failed_diff_does_not_report_empty_paths(self):
        result = {"changed_paths": None}
        with patch.object(changes, "_git", side_effect=subprocess.CalledProcessError(128, "git")):
            changes._compare(Path("."), result, "a" * 40, "b" * 40, "PUSH_ANCESTOR")
        self.assertEqual({
            "changed_paths": None, "comparison_base": "a" * 40,
            "comparison_head": "b" * 40, "comparison_reason": "DIFF_UNAVAILABLE",
        }, result)

    def test_checkout_change_rejected(self):
        event = {"repository": {"id": 1}, "ref": "dev"}
        with patch.object(changes, "_checkout", side_effect=["a" * 40, "b" * 40]), \
                patch.object(changes, "_git", return_value=b""):
            with self.assertRaisesRegex(ConfigError, "checkout changed"):
                changes.resolve(Path("."), "workflow_dispatch", event,
                                event_sha="a" * 40, repository_id=1,
                                source_ref="refs/heads/dev")

    def test_invalid_hosted_context_rejected_before_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            event = Path(tmp) / "event.json"
            event.write_text("{}", encoding="utf-8")
            env = {"GITHUB_EVENT_PATH": str(event), "GITHUB_REPOSITORY_ID": "invalid"}
            with patch.object(changes, "_git") as git:
                for values in ({}, env):
                    with self.subTest(env=values), self.assertRaises(ConfigError):
                        changes.resolve_hosted(Path("."), values)
                git.assert_not_called()

    def test_gitlink_comparison_disables_ignore_configuration(self):
        result = {"changed_paths": None}
        with patch.object(changes, "_git", return_value=b"dependency\0") as git:
            changes._compare(Path("."), result, "a" * 40, "b" * 40, "PUSH_ANCESTOR")
        self.assertIn("--ignore-submodules=none", git.call_args.args)
        self.assertEqual(["dependency"], result["changed_paths"])

    def test_missing_draft_previous_head_keeps_comparison_unavailable(self):
        for action, reason in (("opened", "DRAFT_INCREMENTAL_NOT_APPLICABLE"),
                               ("synchronize", "DRAFT_BEFORE_UNAVAILABLE")):
            with self.subTest(action=action), patch.object(changes, "_git") as git:
                actual = changes._draft_comparison(Path("."), {}, {"action": action})
                self.assertEqual({
                    "comparison_base": None, "comparison_head": None,
                    "changed_paths": None, "comparison_reason": reason,
                }, actual)
                git.assert_not_called()

    def test_regular_first_parent_request_requires_raw_evidence(self):
        with patch.object(changes, "_git") as git:
            for options in ({"regular_first_parent": True},
                            {"regular_first_parent": "true", "change_entries": True}):
                with self.subTest(options=options), self.assertRaises(ConfigError):
                    changes.resolve(Path("."), "push", {}, event_sha="a" * 40,
                                    repository_id=1, source_ref="refs/heads/dev", **options)
            git.assert_not_called()

    def test_regular_first_parent_unavailable_never_eligible(self):
        evidence = {"change_entries": [{"status": "M", "old_mode": "100644",
                                        "new_mode": "100644"}],
                    "event": "push", "comparison_base": "a" * 40,
                    "comparison_head": "b" * 40, "checkout_sha": "b" * 40}
        with patch.object(changes, "_git",
                          side_effect=subprocess.CalledProcessError(128, "git")):
            self.assertEqual({"eligible": False, "reason": "FIRST_PARENT_UNAVAILABLE"},
                             changes._regular_first_parent(Path("."), evidence))

    def test_invalid_merge_requirement_rejected_before_git(self):
        with patch.object(changes, "_git") as git:
            with self.assertRaisesRegex(ConfigError, "invalid PR merge requirement"):
                changes.resolve(Path("."), "push", {}, event_sha="a" * 40,
                                repository_id=1, source_ref="refs/heads/dev",
                                require_pr_merge="true")
            git.assert_not_called()

    def test_invalid_tree_inventory(self):
        for output in (b"partial", b"100644 blob invalid\tci.yml\0",
                       b"100644 blob " + b"a" * 40 + b"\t../ci.yml\0"):
            with self.subTest(output=output), self.assertRaises(ConfigError):
                changes._tree_entries(output)

    def test_configuration_recheck_rejects_changed_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ci.yml").write_text("schema: 1\n", encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "changed during planning"):
                changes.require_configuration(root, {"ci.yml": "0" * 64})

    def test_invalid_event_rejected_before_git(self):
        with patch.object(changes, "_git") as git:
            with self.assertRaises(ConfigError):
                changes.resolve(Path("."), "push", {"repository": {"id": 2}},
                                event_sha="a" * 40, repository_id=1,
                                source_ref="refs/heads/dev")
            git.assert_not_called()
