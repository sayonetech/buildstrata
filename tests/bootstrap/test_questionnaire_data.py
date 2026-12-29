"""Tests for the machine-readable ask_if on every question in data/questionnaire.yaml."""

import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import questionnaire as qn  # noqa: E402
from conditions import parse, referenced_ids  # noqa: E402

DATA = yaml.safe_load((ROOT / "data/questionnaire.yaml").read_text())
QS = {q["id"]: q for s in DATA["sections"] for q in s.get("questions", [])}
DEFAULTS = yaml.safe_load((ROOT / "defaults/house-defaults.yaml").read_text())

# Golden table: the gate phrase of `ask_when` (the text before any ";") and the `ask_if` it must have.
# A changed gate in one column and not the other fails here.
GATES = {
    "Always": "always",
    "D2 = Django": "D2 = Django",  # D18, ADR 0036
    "Unless F2 = Not yet (local only)": "F2 != Not yet",  # ADR 0039
    "F2 set, unless local only": "F2 set and F2 != Not yet",
    "D3 set, unless F2 = Not yet (local only)": "D3 set and F2 != Not yet",
    "Always (filtered by D1)": "always",
    "Always (filtered by D1/D3)": "always",
    "Always (options shortlisted by A9 countries)": "always",
    "Always, after the architecture step": "always",
    "Default, not asked": "never",
    "R1 != No": "R1 != No",
    "R1 != No, after R6": "R1 != No and R6 set",
    "A10 != English only": "A10 != English only",
    "A12 != Standalone": "A12 != Standalone",
    "A12 includes Atlassian": "A12 includes Atlassian",
    "A12 includes CRM": "A12 includes CRM",
    "A12 includes Shopify": "A12 includes Shopify",
    "A12 includes Slack": "A12 includes Slack",
    "A12 includes Teams": "A12 includes Teams",
    "A12 includes WordPress": "A12 includes WordPress",
    "A12 includes extension": "A12 includes extension",
    "A13 != Our own product": "A13 != Our own product",
    "A18 = Answer now": "A18 = Answer now",
    "AI1 != None": "AI1 != None",
    "AI1 = RAG or agents": "AI1 = RAG or AI1 = AI agents or AI1 = Several",
    "AI1 = agents": "AI1 = AI agents or AI1 = Several",
    "AI2 = several": "AI2 = Several",
    "AI5 != None": "AI5 != None",
    "B1 = Microservices": "B1 = Microservices",
    "B1 not pure monolith": "B1 != Monolith",
    "B2 = monorepo / hybrid": "B2 = Single repo or B2 = Hybrid",
    "B4 set": "B4 set",
    "B7 = Yes": "B7 = Yes",
    "C1 = Yes": "C1 = Yes",
    "C1 or E1 = Yes": "C1 = Yes or E1 = Yes",
    "C2 = React/Next": "C2 = Next.js or C2 = React",
    "D12 != None": "D12 != None",
    "D3 set": "D3 set",
    "E1 = Yes": "E1 = Yes",
    "E1 = Yes, except Native or PWA only": "E1 = Yes and E2 != Native and E2 != PWA",
    "F2 set": "F2 set",
    "G1 includes GDPR / DPDP or G2 != None": "G1 includes GDPR or G1 includes DPDP or G2 != None",
    "H3 != No": "H3 != No",
}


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
                self.assertEqual(qid in qn.OWN_QUESTION, "asked even if the architecture is accepted" in when)
                self.assertEqual(bool(q.get("b11_default")), "house default if B11 = Yes" in when)

    def test_ask_if_matches_the_gate_in_ask_when(self):
        for qid, q in QS.items():
            gate = q["ask_when"].split(";")[0].strip()
            with self.subTest(f"{qid}: {gate}"):
                self.assertIn(gate, GATES, f"{qid}: new gate phrase {gate!r}; add it to GATES with its ask_if")
                self.assertEqual(q["ask_if"], GATES[gate])

    def test_r5_comes_after_r6(self):
        self.assertEqual(QS["R5"]["ask_if"], "R1 != No and R6 set")

    def test_every_recommendation_is_option_text(self):
        seen = 0
        for qid, q in QS.items():
            rec = qn.build_question({**q, "section": ""}, {}, DEFAULTS)["recommended"]
            if rec is None:
                continue
            seen += 1
            with self.subTest(qid):
                if q["type"] == "multi":
                    self.assertIsInstance(rec, list)
                    self.assertTrue(rec)
                    for v in rec:
                        self.assertIn(v, q["options"])
                else:
                    self.assertIsInstance(rec, str)
                    self.assertIn(rec, q["options"])
        self.assertGreater(seen, 0)

    def test_b11_always_offered(self):
        self.assertEqual(QS["B11"]["ask_if"], "always")
        self.assertEqual(QS["B11"]["ask_when"], "Always, after the architecture step")

    def test_i5_h8_never_b11_default(self):
        for qid in ("I5", "H8"):
            self.assertFalse(QS[qid].get("b11_default"), qid)


if __name__ == "__main__":
    unittest.main()
