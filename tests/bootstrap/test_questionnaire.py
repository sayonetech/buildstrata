"""Tests for questionnaire.py next: which screen of questions comes next."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import questionnaire as qn  # noqa: E402

MINI = qn.load_questions(Path(__file__).parent / "fixtures" / "questionnaire-mini.yaml")
REAL = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
REAL_DEFAULTS = qn.load_defaults(ROOT / "defaults" / "house-defaults.yaml")


def ans(*pairs, **extra):
    """ans("R1", "Yes, a PRD", ...) -> profile with user answers."""
    answers = {pairs[i]: {"value": pairs[i + 1], "source": "user"} for i in range(0, len(pairs), 2)}
    answers.update(extra)
    return {"answers": answers}


def ids(step):
    return [q["id"] for q in step["screen"]["questions"]]


class NextStepTest(unittest.TestCase):
    def test_empty_profile_starts_with_r1(self):
        step = qn.next_step(MINI, {}, {})
        self.assertEqual(step["screen"]["section"], "R")
        self.assertEqual(ids(step), ["R1"])
        self.assertEqual(step["screen"]["kind"], "choice")

    def test_resume_continues_at_first_unanswered(self):
        p = ans("R1", "No", "A1", "x", "A2", "y", "A3", "Internal")
        step = qn.next_step(MINI, p, {})
        self.assertEqual(ids(step)[0], "A4")

    def test_screen_has_at_most_four_same_section_same_kind(self):
        p = ans("R1", "No", "A1", "x", "A2", "y")
        step = qn.next_step(MINI, p, {})
        self.assertEqual(ids(step), ["A3", "A4", "A5", "A6"])
        self.assertEqual({q["id"][0] for q in step["screen"]["questions"]}, {"A"})
        multi = {q["id"]: q["multi"] for q in step["screen"]["questions"]}
        self.assertTrue(multi["A5"])
        self.assertFalse(multi["A3"])

    def test_text_questions_are_not_mixed_with_choices(self):
        p = ans("R1", "No")
        step = qn.next_step(MINI, p, {})
        self.assertEqual(step["screen"]["kind"], "text")
        self.assertEqual(ids(step), ["A1", "A2"])
        self.assertEqual(step["screen"]["questions"][0]["options"], [])

    def test_unconfirmed_prefill_is_due_with_prefill_value(self):
        p = ans("R1", "No", "A1", "x", "A2", "y", "A3", "Internal")
        p["answers"]["A4"] = {"value": "Live", "source": "prd", "quote": "already in production"}
        step = qn.next_step(MINI, p, {})
        q = step["screen"]["questions"][0]
        self.assertEqual(q["id"], "A4")
        self.assertEqual(q["prefill"], "Live")
        self.assertEqual(q["recommended"], "Live")
        self.assertEqual(q["quote"], "already in production")
        p["answers"]["A4"]["confirmed"] = True
        self.assertNotIn("A4", ids(qn.next_step(MINI, p, {})))

    def test_recommended_is_default_unless_no_default(self):
        p = ans("R1", "No", "A1", "x", "A2", "y")
        step = qn.next_step(MINI, p, {"no_default": ["A4"]})
        rec = {q["id"]: q["recommended"] for q in step["screen"]["questions"]}
        self.assertEqual(rec["A3"], "Internal")
        self.assertIsNone(rec["A4"])
        self.assertEqual(rec["A5"], "Web, iOS")
        self.assertIsNone(step["screen"]["questions"][0]["prefill"])

    def test_b7_yes_hands_over_to_architect(self):
        p = ans("R1", "No", "A1", "x", "A2", "y", "A3", "Internal", "A4", "MVP", "A5", ["Web"], "A6", "1-3", "A7", "EU", "A8", "Cloud")
        p["answers"]["B7"] = {"value": "Yes, propose it", "source": "user"}
        self.assertEqual(qn.next_step(MINI, p, {}), {"action": "architect"})

    def test_b7_yes_does_not_hand_over_while_in_section_a(self):
        p = ans("R1", "No", "B7", "Yes, propose it")
        self.assertIn("screen", qn.next_step(MINI, p, {}))

    def test_b10_accept_skips_architecture_questions(self):
        p = ans("R1", "No", "A1", "x", "A2", "y", "A3", "Internal", "A4", "MVP", "A5", ["Web"], "A6", "1-3", "A7", "EU", "A8", "Cloud")
        p["answers"]["B7"] = {"value": "Yes, propose it", "source": "user"}
        p["answers"]["B10"] = {"value": "Accept", "source": "architect"}
        step = qn.next_step(MINI, p, {})
        self.assertEqual(ids(step), ["B8"])

    def test_b11_yes_skips_b11_default_questions(self):
        p = ans("R1", "No", "B7", "No, ask me the questions", "B11", "Yes, use the defaults")
        due = [q["id"] for q in qn.due_questions(MINI, p)]
        self.assertNotIn("J1", due)
        self.assertIn("A1", due)

    def test_b11_yes_skips_b11_default_questions_except_i5_h8(self):
        p = ans("B11", "Yes, use the defaults")
        due = {q["id"] for q in qn.due_questions(REAL, p)}
        flagged = {q["id"] for q in REAL if q.get("b11_default")}
        self.assertTrue(flagged)
        self.assertFalse(due & flagged)
        self.assertNotIn("I5", flagged)
        self.assertNotIn("H8", flagged)
        # a flagged question that is always due is asked unless B11 = Yes
        always = {q["id"] for q in REAL if q.get("b11_default") and q["ask_if"] == "always"}
        self.assertTrue(always)
        self.assertTrue(always <= {q["id"] for q in qn.due_questions(REAL, {})})

    def test_no_default_ids_are_never_recommended(self):
        banned = set(REAL_DEFAULTS["no_default"]) | {"A18", "A19", "A20", "A21", "A22", "B8", "B9", "B12"}
        profile = {"answers": {}}
        seen = set()
        for _ in range(300):
            step = qn.next_step(REAL, profile, REAL_DEFAULTS)
            if "done" in step:
                break
            if "action" in step:
                profile["answers"]["B10"] = {"value": "Discard", "source": "user"}
                continue
            for q in step["screen"]["questions"]:
                seen.add(q["id"])
                if q["id"] in banned:
                    self.assertIsNone(q["recommended"], q["id"])
                value = q["options"][0] if q["options"] else "text"
                profile["answers"][q["id"]] = {"value": [value] if q["multi"] else value, "source": "user"}
        else:
            self.fail("walk did not finish")
        self.assertTrue(banned & seen)

    def test_screen_is_the_first_due_questions_in_file_order(self):
        step = qn.next_step(REAL, {}, REAL_DEFAULTS)
        due = [q["id"] for q in qn.due_questions(REAL, {})]
        got = ids(step)
        self.assertEqual(got, due[: len(got)])
        self.assertGreater(len(got), 0)
        # a profile where text and choice questions interleave in section R: still exactly a prefix of the due list
        p = ans("R1", "Yes, a PRD / requirement doc")
        due = [q["id"] for q in qn.due_questions(REAL, p)]
        got = ids(qn.next_step(REAL, p, REAL_DEFAULTS))
        self.assertEqual(got, due[: len(got)])

    def test_screen_stops_at_the_first_question_of_the_other_kind(self):
        p = ans("R1", "No")  # MINI: A1, A2 text then A3.. choices; a text question later must not be pulled up
        step = qn.next_step(MINI, p, {})
        self.assertEqual(ids(step), ["A1", "A2"])
        p = ans("R1", "No", "A1", "x", "A2", "y", "A3", "Internal", "A4", "MVP", "A5", ["Web"], "A6", "1-3", "A7", "EU", "A8", "Cloud")
        p["answers"]["B1"] = {"value": "Monorepo", "source": "user"}
        p["answers"]["B7"] = {"value": "No, ask me the questions", "source": "user"}
        # B8 is text, B11 is a choice: B8 comes alone
        self.assertEqual(ids(qn.next_step(MINI, p, {})), ["B8"])

    def test_unconfirmed_prefill_does_not_hand_over_to_architect(self):
        p = ans("R1", "No", "A1", "x", "A2", "y", "A3", "Internal", "A4", "MVP", "A5", ["Web"], "A6", "1-3", "A7", "EU", "A8", "Cloud")
        p["answers"]["B7"] = {"value": "Yes, propose it", "source": "prd", "quote": "let Claude propose"}
        step = qn.next_step(MINI, p, {})
        self.assertNotEqual(step, {"action": "architect"})
        self.assertEqual(ids(step), ["B1", "B7"])

    def test_unconfirmed_prefill_does_not_drive_conditions(self):
        p = ans("R1", "No")
        p["answers"]["R1"] = {"value": "Yes, a PRD", "source": "prd"}
        due = [q["id"] for q in qn.due_questions(MINI, p)]
        self.assertIn("R1", due)
        self.assertNotIn("R2", due)  # R2 is gated on R1 = Yes
        p["answers"]["R1"]["confirmed"] = True
        self.assertIn("R2", [q["id"] for q in qn.due_questions(MINI, p)])

    def test_unconfirmed_b10_accept_and_b11_yes_do_not_skip(self):
        p = ans()
        p["answers"]["B10"] = {"value": "Accept", "source": "prd"}
        p["answers"]["B11"] = {"value": "Yes, use the defaults", "source": "prd"}
        due = [q["id"] for q in qn.due_questions(MINI, p)]
        self.assertIn("B1", due)
        self.assertIn("J1", due)

    def test_a18_hands_over_to_architect_on_real_questionnaire(self):
        p = {"answers": {}}
        for q in REAL:
            if q["id"] == "A18":
                break
            p["answers"][q["id"]] = {"value": (q.get("options") or ["x"])[0], "source": "user"}
        p["answers"]["B7"] = {"value": "Yes, propose it", "source": "user"}
        self.assertEqual(qn.due_questions(REAL, p)[0]["id"], "A18")
        self.assertEqual(qn.next_step(REAL, p, REAL_DEFAULTS), {"action": "architect"})

    def test_done_when_nothing_due(self):
        p = ans("R1", "No", "A1", "x", "A2", "y", "A3", "Internal", "A4", "MVP", "A5", ["Web"], "A6", "1-3", "A7", "EU", "A8", "Cloud")
        p["answers"].update(
            {
                "B1": {"value": "Monorepo", "source": "user"},
                "B7": {"value": "No, ask me the questions", "source": "user"},
                "B8": {"value": "5k", "source": "user"},
                "B11": {"value": "No, ask me", "source": "user"},
                "J1": {"value": "Free", "source": "user"},
            }
        )
        self.assertEqual(qn.next_step(MINI, p, {}), {"done": True})


class CliTest(unittest.TestCase):
    def test_cli_prints_json(self):
        out = subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / "questionnaire.py"), "next", "--profile", "/nonexistent/profile.yaml"],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(out.stdout)
        self.assertIn("screen", data)
        self.assertEqual(data["screen"]["questions"][0]["id"], "R1")


if __name__ == "__main__":
    unittest.main()
