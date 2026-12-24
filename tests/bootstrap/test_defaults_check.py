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
        self.assertEqual(problems({"X1": "Yes", "X2": ["A, b", "C"]}), [])

    def test_never_asked_default_must_be_listed(self):
        out = problems({"X2": ["A, b", "C"]})
        self.assertEqual(len(out), 1)
        self.assertIn("X1", out[0])

    def test_paraphrase_fails(self):
        out = problems({"X1": "Yes!", "X2": ["A, b", "C"]})
        self.assertTrue(any("X1" in p and "option" in p for p in out), out)

    def test_valid_option_that_is_not_the_default_fails(self):
        out = problems({"X1": "No", "X2": ["A, b", "C"]})
        self.assertTrue(any("X1" in p and "default" in p for p in out), out)

    def test_multi_item_must_be_an_option(self):
        out = problems({"X1": "Yes", "X2": ["A, b", "Z"]})
        self.assertTrue(any("X2" in p for p in out), out)

    def test_unknown_id_fails(self):
        self.assertTrue(any("ZZ" in p for p in problems({"X1": "Yes", "X2": ["A, b", "C"], "ZZ": "x"})))

    def test_real_house_defaults_pass(self):
        check.errors.clear()
        check.check_ids_and_defaults()
        self.assertEqual(check.errors, [])


if __name__ == "__main__":
    unittest.main()
