"""Tests for the questionnaire ask_if condition grammar."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "bootstrap" / "scripts"))

from conditions import answer_values, evaluate, parse, referenced_ids  # noqa: E402

A = {
    "C1": {"value": "Yes"},
    "A12": {"value": ["Standalone (our own web / mobile app)", "Shopify app"]},
    "B2": {"value": "Hybrid (apps monorepo + separate infra)"},
    "D2": {"value": "Other", "other": "Hono"},
}


class ConditionsTest(unittest.TestCase):
    def test_always_and_never(self):
        self.assertTrue(evaluate("always", {}))
        self.assertFalse(evaluate("never", A))

    def test_equals_is_prefix_and_case_insensitive(self):
        self.assertTrue(evaluate("B2 = hybrid", A))
        self.assertFalse(evaluate("B2 = apps", A))

    def test_not_equals_on_multi_is_any_other_value(self):
        self.assertTrue(evaluate("A12 != Standalone", A))

    def test_not_equals_false_when_only_that_value(self):
        self.assertFalse(evaluate("A12 != Standalone", {"A12": {"value": ["Standalone (our own web / mobile app)"]}}))

    def test_unanswered_makes_every_op_false(self):
        for e in ("E1 = Yes", "E1 != No", "E1 includes x", "E1 set"):
            self.assertFalse(evaluate(e, A), e)

    def test_set(self):
        self.assertTrue(evaluate("C1 set", A))

    def test_and_binds_tighter_than_or(self):
        self.assertTrue(evaluate("C1 = No and B2 = Hybrid or C1 = Yes", A))
        self.assertFalse(evaluate("C1 = No and B2 = Hybrid or C1 = No", A))
        self.assertTrue(evaluate("C1 = Yes and B2 = Hybrid or C1 = No", A))

    def test_includes_is_substring(self):
        self.assertTrue(evaluate("A12 includes shopify", A))
        self.assertTrue(evaluate("A12 includes mobile", A))

    def test_other_text_is_matched(self):
        self.assertTrue(evaluate("D2 includes hono", A))
        self.assertTrue(evaluate("D2 = other", A))

    def test_bare_value_answers(self):
        self.assertTrue(evaluate("C1 = yes", {"C1": "Yes"}))
        self.assertTrue(evaluate("A12 includes b", {"A12": ["a", "b"]}))

    def test_answer_values(self):
        self.assertEqual(answer_values(A, "D2"), ["other", "hono"])
        self.assertEqual(answer_values(A, "C1"), ["yes"])
        self.assertEqual(answer_values(A, "ZZ9"), [])

    def test_lowercase_suffix_ids(self):
        self.assertEqual(referenced_ids("H1b set or AI14 = Yes"), {"H1b", "AI14"})
        self.assertEqual(referenced_ids("always"), set())

    def test_parse_shape(self):
        got = parse("C1 = Yes and B2 set or A12 includes x")
        self.assertEqual(got, [[("C1", "=", "Yes"), ("B2", "set", "")], [("A12", "includes", "x")]])

    def test_conditions_accept_pack_ids(self):
        self.assertEqual(parse("pack.toolchain = node and C1 = Yes"), [[("pack.toolchain", "=", "node"), ("C1", "=", "Yes")]])
        self.assertEqual(referenced_ids("pack.health_port set"), {"pack.health_port"})
        for bad in ("pack. set", "pack.Test set", "repo.stack set"):
            with self.subTest(bad), self.assertRaises(ValueError):
                parse(bad)

    def test_bad_expression_raises(self):
        with self.assertRaisesRegex(ValueError, "C1 ="):
            parse("C1 = ")
        with self.assertRaises(ValueError):
            parse("")
        with self.assertRaises(ValueError):
            parse("c1 = yes")


if __name__ == "__main__":
    unittest.main()
