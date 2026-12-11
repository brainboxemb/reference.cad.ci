"""Verify the shared existing Rust profile and runner decisions."""

import copy
import unittest
from unittest.mock import patch

from cad_reference_ci import profiles
from cad_reference_ci.roots import ConfigError


class ProfileSelectionTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "selected_profile": "fast",
            "extended_profile": "extended",
            "profiles": {
                "fast": {"platforms": ["linux"]},
                "extended": {"platforms": ["linux", "windows"], "secondary_profile": "native"},
                "native": {"platforms": ["linux"]},
                "all": {"platforms": ["linux", "macos", "windows"],
                        "secondary_profile": "native"},
            },
        }

    def test_normal_extended_and_explicit_profiles(self):
        self.assertEqual("fast", profiles.ci_profile(self.config))
        self.assertEqual("native", profiles.ci_profile(self.config, "native"))
        self.assertEqual("extended", profiles.ci_profile(self.config, extended=True))
        for requested in ("fast", "extended", "missing"):
            with self.subTest(requested=requested), self.assertRaises(ConfigError):
                profiles.ci_profile(self.config, requested, True)
        with self.assertRaises(ConfigError):
            profiles.ci_profile(self.config, "missing")
        with self.assertRaises(ConfigError):
            profiles.ci_profile(self.config, extended=1)

    def test_secondary_runner_order_and_direct_dispatch(self):
        self.assertEqual([], profiles.secondary_runners(self.config, "fast"))
        self.assertEqual(["macos-latest", "windows-latest"],
                         profiles.secondary_runners(self.config, "all"))
        with patch.object(profiles.platform, "system", return_value="Windows"):
            self.assertEqual("native", profiles.dispatch_profile(
                self.config, "extended", "windows-latest"))
            self.assertEqual("native", profiles.dispatch_profile(
                self.config, "native", "windows-latest"))
            with self.assertRaisesRegex(ConfigError, "does not support"):
                profiles.dispatch_profile(self.config, "fast", "windows-latest")
        with patch.object(profiles.platform, "system", return_value="Darwin"):
            self.assertEqual("native", profiles.dispatch_profile(
                self.config, "all", "macos-latest"))

    def test_no_target_does_not_observe_runner(self):
        with patch.object(profiles.platform, "system") as system:
            self.assertEqual("fast", profiles.dispatch_profile(self.config))
            system.assert_not_called()

    def test_invalid_profiles_platforms_and_secondary_declarations(self):
        for platforms in ([], ["windows"], ["linux", "linux"], ["linux", "other"]):
            config = copy.deepcopy(self.config)
            config["profiles"]["fast"]["platforms"] = platforms
            with self.subTest(platforms=platforms), self.assertRaises(ConfigError):
                profiles.secondary_runners(config, "fast")
        for secondary in (None, "unknown", "extended"):
            config = copy.deepcopy(self.config)
            config["profiles"]["all"]["secondary_profile"] = secondary
            with self.subTest(secondary=secondary), self.assertRaises(ConfigError):
                profiles.secondary_runners(config, "all")

    def test_unknown_runner_and_actual_runner_mismatch(self):
        with patch.object(profiles.platform, "system", return_value="Linux") as system:
            with self.assertRaisesRegex(ConfigError, "Unknown runner"):
                profiles.dispatch_profile(self.config, "all", "unknown")
            system.assert_not_called()
            with self.assertRaisesRegex(ConfigError, "Runner mismatch"):
                profiles.dispatch_profile(self.config, "all", "windows-latest")
            self.assertEqual("all", profiles.dispatch_profile(
                self.config, "all", "ubuntu-latest"))


    def test_action_selection_preserves_requested_and_prerequisite_order(self):
        config = copy.deepcopy(self.config)
        config["actions"] = {
            "first": {"needs": []}, "second": {"needs": []},
            "local": {"needs": ["first"]}, "remote": {"needs": ["second", "first"]},
        }
        config["profiles"]["fast"]["actions"] = ["remote", "local"]
        self.assertEqual(["second", "first", "remote", "local"],
                         profiles.profile_actions(config, "fast"))
        for bad in (["missing"], ["local", "local"], "local"):
            config["profiles"]["fast"]["actions"] = bad
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                profiles.profile_actions(config, "fast")
        config["profiles"]["fast"]["actions"] = ["local"]
        config["actions"]["remote"]["needs"] = ["unknown"]
        with self.assertRaises(ConfigError):
            profiles.profile_actions(config, "fast")
