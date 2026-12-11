"""Verify stable ordering and rejection of invalid owner dependency data."""

import unittest

from cad_reference_ci.dependencies import dependent_order, prerequisite_order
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

    def test_empty_selection_and_empty_graph(self):
        self.assertEqual((), prerequisite_order({}, []))
        self.assertEqual((), dependent_order({}, []))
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
