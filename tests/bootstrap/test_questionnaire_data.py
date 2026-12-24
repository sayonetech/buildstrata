"""Tests for the machine-readable ask_if on every question in data/questionnaire.yaml."""

import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

from conditions import parse, referenced_ids  # noqa: E402

DATA = yaml.safe_load((ROOT / "data/questionnaire.yaml").read_text())
QS = {q["id"]: q for s in DATA["sections"] for q in s.get("questions", [])}


class QuestionnaireAskIfTest(unittest.TestCase):
    def test_every_question_has_a_valid_ask_if(self):
        for qid, q in QS.items():
            with self.subTest(qid):
                self.assertIn("ask_if", q)
                parse(q["ask_if"])
                for ref in referenced_ids(q["ask_if"]):
                    self.assertIn(ref, QS, f"{qid} references unknown {ref}")

    def test_every_value_in_ask_if_prefixes_an_option(self):
        for qid, q in QS.items():
            for group in parse(q["ask_if"]):
                for ref, op, value in group:
                    if op == "set":
                        continue
                    with self.subTest(f"{qid}: {ref} {op} {value}"):
                        options = [str(o).lower() for o in QS[ref].get("options", [])]
                        self.assertTrue(options, f"{ref} has no options to match against")
                        v = value.lower()
                        if op == "includes":
                            ok = any(v in o for o in options)
                        else:
                            ok = any(o.startswith(v) for o in options)
                        self.assertTrue(ok, f"{value!r} matches no option of {ref}")

    def test_flags_match_wording(self):
        for qid, q in QS.items():
            when = q.get("ask_when", "")
            with self.subTest(qid):
                self.assertEqual(bool(q.get("skip_if_architecture")), "skipped if the architecture is accepted" in when)
                self.assertEqual(bool(q.get("b11_default")), "house default if B11 = Yes" in when)

    def test_b11_always_offered(self):
        self.assertEqual(QS["B11"]["ask_if"], "always")
        self.assertEqual(QS["B11"]["ask_when"], "Always, after the architecture step")

    def test_i5_h8_never_b11_default(self):
        for qid in ("I5", "H8"):
            self.assertFalse(QS[qid].get("b11_default"), qid)


if __name__ == "__main__":
    unittest.main()
