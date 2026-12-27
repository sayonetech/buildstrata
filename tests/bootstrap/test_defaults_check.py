"""scripts/check.py: house `unasked` values are exact option text and equal the questionnaire default."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check  # noqa: E402

QS = {
    "X1": {"id": "X1", "type": "single", "options": ["Yes", "No"], "default": "Yes", "ask_if": "never"},
    "X2": {"id": "X2", "type": "multi", "options": ["A, b", "C"], "default": "A, b, C", "ask_if": "never"},
    "X3": {"id": "X3", "type": "single", "options": ["P", "Q"], "default": "P", "ask_if": "always"},
    "X5": {"id": "X5", "type": "text", "default": "free text", "ask_if": "never"},
    "X4": {"id": "X4", "type": "single", "options": ["P", "Q"], "ask_if": "never"},
}


def problems(unasked):
    check.errors.clear()
    check.check_unasked({"unasked": unasked}, QS)
    out = list(check.errors)
    check.errors.clear()
    return out


class UnaskedCheckTest(unittest.TestCase):
    def test_valid_passes(self):
        self.assertEqual(problems({"X1": "Yes", "X2": ["A, b", "C"], "X5": "free text"}), [])

    def test_a_question_without_options_is_not_checked_for_option_membership(self):
        self.assertEqual(problems({"X1": "Yes", "X2": ["A, b", "C"], "X5": "free text"}), [])

    def test_a_default_is_split_on_commas_only(self):
        self.assertIsNone(check.split_multi("A / B", ["A", "B"]))
        self.assertEqual(check.split_multi("A, B", ["A", "B"]), ["A", "B"])

    def test_never_asked_default_must_be_listed(self):
        out = problems({"X2": ["A, b", "C"], "X5": "free text"})
        self.assertEqual(len(out), 1)
        self.assertIn("X1", out[0])

    def test_paraphrase_fails(self):
        out = problems({"X1": "Yes!", "X2": ["A, b", "C"], "X5": "free text"})
        self.assertTrue(any("X1" in p and "option" in p for p in out), out)

    def test_valid_option_that_is_not_the_default_fails(self):
        out = problems({"X1": "No", "X2": ["A, b", "C"], "X5": "free text"})
        self.assertTrue(any("X1" in p and "default" in p for p in out), out)

    def test_multi_item_must_be_an_option(self):
        out = problems({"X1": "Yes", "X2": ["A, b", "Z"], "X5": "free text"})
        self.assertTrue(any("X2" in p for p in out), out)

    def test_unknown_id_fails(self):
        self.assertTrue(any("ZZ" in p for p in problems({"X1": "Yes", "X2": ["A, b", "C"], "X5": "free text", "ZZ": "x"})))

    def test_an_asked_question_cannot_be_listed_as_unasked(self):
        # #95: six asked questions were listed here, so the summary showed them as "not asked"
        out = problems({"X1": "Yes", "X2": ["A, b", "C"], "X5": "free text", "X3": "P"})
        self.assertTrue(any("X3" in p and "is asked" in p for p in out), out)

    def test_real_house_defaults_pass(self):
        check.errors.clear()
        check.check_ids_and_defaults()
        self.assertEqual(check.errors, [])


if __name__ == "__main__":
    unittest.main()
