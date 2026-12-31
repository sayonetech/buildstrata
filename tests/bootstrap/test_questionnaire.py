"""Tests for questionnaire.py next: which screen of questions comes next."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import questionnaire as qn  # noqa: E402

MINI = qn.load_questions(Path(__file__).parent / "fixtures" / "questionnaire-mini.yaml")
REAL = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
REAL_BY_ID = {q["id"]: q for q in REAL}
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
        self.assertEqual(q["recommended"], "MVP")  # the design default, never the pre-fill
        self.assertEqual(q["quote"], "already in production")
        p["answers"]["A4"]["confirmed"] = True
        self.assertNotIn("A4", ids(qn.next_step(MINI, p, {})))

    def test_recommended_is_default_unless_no_default(self):
        p = ans("R1", "No", "A1", "x", "A2", "y")
        step = qn.next_step(MINI, p, {"no_default": ["A4"]})
        rec = {q["id"]: q["recommended"] for q in step["screen"]["questions"]}
        self.assertEqual(rec["A3"], "Internal")
        self.assertIsNone(rec["A4"])
        self.assertEqual(rec["A5"], ["Web", "iOS"])  # a multi without a house list: its questionnaire default (#95)
        self.assertIsNone(step["screen"]["questions"][0]["prefill"])
        step = qn.next_step(MINI, p, {"b11": {"A5": ["iOS"]}})
        self.assertEqual({q["id"]: q["recommended"] for q in step["screen"]["questions"]}["A5"], ["iOS"])
        step = qn.next_step(MINI, p, {"b11": {"A5": ["Web", "Desktop"]}})
        self.assertIsNone({q["id"]: q["recommended"] for q in step["screen"]["questions"]}["A5"])

    def test_single_default_that_is_not_an_option_is_not_recommended(self):
        qs = [dict(q) for q in MINI]
        next(q for q in qs if q["id"] == "A3")["default"] = "No fixed default: best fit"
        step = qn.next_step(qs, ans("R1", "No", "A1", "x", "A2", "y"), {})
        self.assertIsNone(step["screen"]["questions"][0]["recommended"])

    def test_prd_prefill_of_a_no_default_id_is_not_recommended(self):
        p = {"answers": {}}
        p["answers"]["D1"] = {"value": "Python", "source": "prd", "quote": "the team writes Python"}
        q = qn.build_question(next(q for q in REAL if q["id"] == "D1"), p, REAL_DEFAULTS)
        self.assertIsNone(q["recommended"])
        self.assertEqual(q["prefill"], "Python")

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
        due = [q["id"] for q in qn.due_questions(MINI, p, {})]
        self.assertNotIn("J1", due)
        self.assertIn("A1", due)

    def test_defaults_are_required(self):
        with self.assertRaises(TypeError):
            qn.due_questions(REAL, {})

    def test_b11_yes_still_asks_no_default_ids(self):
        due = {q["id"] for q in qn.due_questions(REAL, ans("B11", "Yes, use the defaults"), REAL_DEFAULTS)}
        self.assertIn("I4", due)
        self.assertTrue({q["id"] for q in REAL if q.get("b11_default")} & set(REAL_DEFAULTS["no_default"]))

    def test_extra_questions_count_as_answering_r5(self):
        p = ans("R1", "Yes, a PRD / requirement doc", "R6", "docs/estimation/e.md: 1,100 hours")
        self.assertIn("R5", [q["id"] for q in qn.due_questions(REAL, p, REAL_DEFAULTS)])
        p["extra_questions"] = [{"question": "q", "answer": "a", "prd_ref": "1"}]
        self.assertNotIn("R5", [q["id"] for q in qn.due_questions(REAL, p, REAL_DEFAULTS)])
        p["extra_questions"] = []
        self.assertIn("R5", [q["id"] for q in qn.due_questions(REAL, p, REAL_DEFAULTS)])

    def test_r5_is_not_due_until_r6_is_answered(self):
        p = ans(
            "R1", "Yes, a PRD / requirement doc", "R2", "docs/requirements/prd.md", "R3", "Yes, pre-fill and I confirm", "R4", "MVP only"
        )
        due = [q["id"] for q in qn.due_questions(REAL, p, REAL_DEFAULTS)]
        self.assertNotIn("R5", due)
        step = qn.next_step(REAL, p, REAL_DEFAULTS)
        self.assertIn("R6", ids(step))
        self.assertNotIn("R5", ids(step))
        p["answers"]["R6"] = {"value": "docs/estimation/e.md: 1,100 hours", "source": "user"}
        self.assertEqual(ids(qn.next_step(REAL, p, REAL_DEFAULTS)), ["R5"])

    def test_after_architect_discard_b11_comes_next(self):
        p = {"answers": {}}
        for q in REAL:
            if q["section"] == "B":
                break
            p["answers"][q["id"]] = {"value": (q.get("options") or ["x"])[0], "source": "user"}
        p["extra_questions"] = [{"question": "q", "answer": "a", "prd_ref": "1"}]
        for qid, v in (("B7", "Yes, propose it"), ("B10", "Discard")):
            p["answers"][qid] = {"value": v, "source": "user"}
        for qid, v in (("B8", "Under $100 / month"), ("B9", "Under 1 month"), ("B12", ["None"])):
            q = next(x for x in REAL if x["id"] == qid)
            v = (q.get("options") or [v])[0] if q["type"] != "multi" else [q["options"][0]]
            p["answers"][qid] = {"value": v, "source": "user"}
        due = [q["id"] for q in qn.due_questions(REAL, p, REAL_DEFAULTS)]
        self.assertEqual(due[0], "B11", due[:5])
        self.assertEqual(ids(qn.next_step(REAL, p, REAL_DEFAULTS))[0], "B11")

    def test_b11_yes_skips_b11_default_questions_except_i5_h8(self):
        p = ans("B11", "Yes, use the defaults")
        due = {q["id"] for q in qn.due_questions(REAL, p, REAL_DEFAULTS)}
        fitted = set(REAL_DEFAULTS["no_default"])
        flagged = {q["id"] for q in REAL if q.get("b11_default")} - fitted
        self.assertTrue(flagged)
        self.assertFalse(due & flagged)
        self.assertNotIn("I5", flagged)
        self.assertNotIn("H8", flagged)
        # a flagged question that is always due is asked unless B11 = Yes
        always = {q["id"] for q in REAL if q.get("b11_default") and q["ask_if"] == "always"}
        self.assertTrue(always)
        self.assertTrue(always <= {q["id"] for q in qn.due_questions(REAL, {}, REAL_DEFAULTS)})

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
            for q in step.get("screen", {}).get("questions", []):
                seen.add(q["id"])
                if q["id"] in banned:
                    self.assertIsNone(q["recommended"], q["id"])
                value = q["options"][0] if q["options"] else "text"
                profile["answers"][q["id"]] = {"value": [value] if q["multi"] else value, "source": "user"}
                if q["asked_with"]:
                    profile["answers"][q["id"]]["asked_with"] = q["asked_with"]
        else:
            self.fail("walk did not finish")
        self.assertTrue(banned & seen)

    def test_screen_is_the_first_due_questions_in_file_order(self):
        step = qn.next_step(REAL, {}, REAL_DEFAULTS)
        due = [q["id"] for q in qn.due_questions(REAL, {}, REAL_DEFAULTS)]
        got = ids(step)
        self.assertEqual(got, due[: len(got)])
        self.assertGreater(len(got), 0)
        # a profile where text and choice questions interleave in section R: still exactly a prefix of the due list
        p = ans("R1", "Yes, a PRD / requirement doc")
        due = [q["id"] for q in qn.due_questions(REAL, p, REAL_DEFAULTS)]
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
        due = [q["id"] for q in qn.due_questions(MINI, p, {})]
        self.assertIn("R1", due)
        self.assertNotIn("R2", due)  # R2 is gated on R1 = Yes
        p["answers"]["R1"]["confirmed"] = True
        self.assertIn("R2", [q["id"] for q in qn.due_questions(MINI, p, {})])

    def test_unconfirmed_b10_accept_and_b11_yes_do_not_skip(self):
        p = ans()
        p["answers"]["B10"] = {"value": "Accept", "source": "prd"}
        p["answers"]["B11"] = {"value": "Yes, use the defaults", "source": "prd"}
        due = [q["id"] for q in qn.due_questions(MINI, p, {})]
        self.assertIn("B1", due)
        self.assertIn("J1", due)

    def test_a18_hands_over_to_architect_on_real_questionnaire(self):
        p = {"answers": {}}
        for q in REAL:
            if q["id"] == "A18":
                break
            p["answers"][q["id"]] = {"value": (q.get("options") or ["x"])[0], "source": "user"}
        p["answers"]["B7"] = {"value": "Yes, propose it", "source": "user"}
        self.assertEqual(qn.due_questions(REAL, p, REAL_DEFAULTS)[0]["id"], "A18")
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


def before_b2(**answers):
    """Every question up to B11 answered, an accepted proposal, and the apps: what is due next is B2 or section F."""
    p = {"answers": {}, "extra_questions": [{"question": "q", "answer": "a", "prd_ref": "1"}]}
    for q in REAL:
        if q["section"] in ("R", "A") or q["id"] in ("B8", "B9", "B12"):
            value = (q.get("options") or ["x"])[0]
            p["answers"][q["id"]] = {"value": [value] if q["type"] == "multi" else value, "source": "user"}
    picks = {"B7": "Yes, propose it", "B10": "Accept", "B11": "Yes, use the defaults", "C1": "Yes", "E1": "No"} | answers
    p["answers"].update({qid: {"value": v, "source": "user"} for qid, v in picks.items()})
    return p


MULTI, SINGLE = "Multi-repo (FE, BE, mobile, infra)", "Single repo (monorepo)"


class Issue121Test(unittest.TestCase):
    """#121, ADR 0046: an accepted architecture never settles the repo layout or the hosting on its own."""

    def due(self, p):
        return [q["id"] for q in qn.due_questions(REAL, p, REAL_DEFAULTS)]

    def screen(self, p):
        return qn.next_step(REAL, p, REAL_DEFAULTS)["screen"]["questions"]

    def test_an_accepted_proposal_still_asks_b2_and_the_hosting(self):
        p = before_b2()
        for qid, v in (("B2", SINGLE), ("F1", "OpenTofu"), ("F2", "GCP"), ("F3", "Serverless functions")):
            p["answers"][qid] = {"value": v, "source": "architect"}
        first = self.screen(p)
        self.assertEqual([q["id"] for q in first], ["B2"])  # on its own, right after Accept
        self.assertEqual((first[0]["proposed"], first[0]["recommended"]), (SINGLE, MULTI))
        self.assertEqual(first[0]["asked_with"], {"C1": "Yes", "E1": "No"})
        self.assertIn("B2: still to ask", qn.check_profile(REAL, p, REAL_DEFAULTS, ready=True))
        p["answers"]["B2"].update(confirmed=True, asked_with=first[0]["asked_with"])
        second = self.screen(p)
        self.assertEqual([(q["id"], q["proposed"], q["recommended"]) for q in second], [("F2", "GCP", "AWS")])
        p["answers"]["F2"]["confirmed"] = True
        third = self.screen(p)
        self.assertEqual([(q["id"], q["proposed"]) for q in third], [("F1", "OpenTofu"), ("F3", "Serverless functions")])
        p["answers"]["F1"] = {"value": "Terraform", "source": "user"}
        p["answers"]["F3"]["confirmed"] = True
        self.assertFalse({"B2", "F1", "F2", "F3"} & set(self.due(p)))

    def test_they_are_asked_even_when_the_architect_wrote_no_value(self):
        due = self.due(before_b2())
        self.assertIn("B2", due)
        self.assertIn("F2", due)

    def test_the_quote_behind_a_proposed_value_comes_with_it(self):
        p = before_b2()
        p["answers"]["F2"] = {"value": "Azure", "source": "architect", "quote": "We host on Azure."}
        q = qn.build_question(REAL_BY_ID["F2"], p, REAL_DEFAULTS, REAL_BY_ID)
        self.assertEqual((q["proposed"], q["quote"], q["recommended"]), ("Azure", "We host on Azure.", "AWS"))

    def test_an_unconfirmed_proposal_drives_no_condition(self):
        p = before_b2()
        p["answers"]["F2"] = {"value": "Not yet (local only)", "source": "architect"}
        self.assertNotIn("F2", qn.confirmed_answers(p))

    def test_changing_an_app_asks_b2_again_with_the_current_answer(self):
        for qid, new in (("E1", "Yes"), ("C1", "No")):
            with self.subTest(qid):
                p = before_b2()
                p["answers"]["B2"] = {"value": SINGLE, "source": "user", "asked_with": {"C1": "Yes", "E1": "No"}}
                self.assertNotIn("B2", self.due(p))
                p["answers"][qid]["value"] = new
                first = self.screen(p)
                self.assertEqual([q["id"] for q in first], ["B2"])
                self.assertEqual((first[0]["current"], first[0]["asked_with"][qid]), (SINGLE, new))

    def test_an_answered_b2_also_waits_while_an_app_question_is_open(self):
        p = before_b2()
        p["answers"]["B2"] = {"value": SINGLE, "source": "user", "asked_with": {"C1": "Yes", "E1": "No"}}
        e1 = p["answers"].pop("E1")
        self.assertNotIn("B2", self.due(p))
        p["answers"]["E1"] = {**e1, "value": "Yes"}
        self.assertIn("B2", self.due(p))

    def test_without_a_proposal_b2_waits_for_the_apps(self):
        p = ans("B7", "No, ask me the questions")
        self.assertNotIn("B2", self.due(p))
        p["answers"]["C1"] = {"value": "Yes", "source": "user"}
        self.assertNotIn("B2", self.due(p))
        p["answers"]["E1"] = {"value": "No", "source": "user"}
        self.assertIn("B2", self.due(p))

    def test_a_draft_that_does_not_say_which_apps_b2_was_chosen_for_asks_it_again(self):
        p = complete_profile()
        self.assertEqual(p["answers"]["B2"]["asked_with"], {"C1": "Yes", "E1": "Yes"})
        del p["answers"]["B2"]["asked_with"]
        self.assertEqual(qn.check_profile(REAL, p, REAL_DEFAULTS, ready=True), ["B2: still to ask"])
        self.assertEqual([(q["id"], q["current"]) for q in self.screen(p)], [("B2", p["answers"]["B2"]["value"])])

    def test_a_profile_approved_before_keeps_the_architects_answers(self):
        p = before_b2()
        p["answers"]["F2"] = {"value": "AWS", "source": "architect"}
        self.assertNotIn("F2", qn.confirmed_answers(p))
        self.assertIn("F2", self.due(p))
        p["status"] = "approved"
        self.assertIn("F2", qn.confirmed_answers(p))
        self.assertNotIn("F2", self.due(p))

    def test_an_app_added_after_accept_gets_its_stack_question(self):
        p = before_b2(E1="Yes")
        self.assertIn("E2", self.due(p))
        p["answers"]["E2"] = {"value": "Flutter", "source": "architect"}
        self.assertNotIn("E2", self.due(p))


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

    def test_next_stops_on_unquoted_yes_no(self):
        # YAML 1.1 reads an unquoted Yes/No as true/false; `C1 = Yes` would then be false and
        # the web-frontend questions would be skipped without a word. `next` must stop instead.
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp) / "project-profile.yaml"
            profile.write_text("answers:\n  C1: {value: Yes, source: user}\n", encoding="utf-8")
            out = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "questionnaire.py"), "next", "--profile", str(profile)],
                capture_output=True,
                text=True,
            )
        self.assertEqual(out.returncode, 1)
        self.assertEqual(out.stdout, "")
        self.assertIn("C1", out.stderr)
        self.assertIn('"Yes"', out.stderr)


FIXTURES = Path(__file__).parent / "fixtures"


def check(profile):
    return qn.check_profile(REAL, profile, REAL_DEFAULTS)


def mention(problems, qid):
    return [p for p in problems if qid in p]


class CheckProfileTest(unittest.TestCase):
    def test_good_profile_passes(self):
        self.assertEqual(check(qn.load_yaml_file(FIXTURES / "profile-good.yaml")), [])

    def test_free_text_value_fails_with_allowed_options(self):
        problems = check(ans("D3", "Postgres"))
        hit = mention(problems, "D3")
        self.assertTrue(hit, problems)
        self.assertIn("PostgreSQL", hit[0])

    def test_default_on_no_default_id_fails(self):
        p = {"answers": {"D1": {"value": "Go", "source": "default"}}}
        self.assertTrue(mention(check(p), "D1"))

    def test_default_on_i5_and_h8_fails(self):
        p = {"answers": {"I5": {"value": "Linear", "source": "default"}, "H8": {"value": "2 human approvals", "source": "default"}}}
        problems = check(p)
        self.assertTrue(mention(problems, "I5"))
        self.assertTrue(mention(problems, "H8"))

    def test_default_on_other_ids_is_fine(self):
        p = {"answers": {"D3": {"value": "PostgreSQL", "source": "default"}}}
        self.assertEqual(check(p), [])

    def test_approved_needs_who_and_when(self):
        problems = check({"status": "approved", "answers": {}})
        self.assertTrue(any("approved_by" in x for x in problems), problems)
        self.assertTrue(any("approved_at" in x for x in problems), problems)
        ok = check({"status": "approved", "approved_by": "Lee", "approved_at": "2026-12-24", "answers": {}})
        self.assertFalse([x for x in ok if "approved_" in x], ok)

    def test_bad_status_and_source_fail(self):
        self.assertTrue(check({"status": "final", "answers": {}}))
        self.assertTrue(mention(check({"answers": {"D3": {"value": "PostgreSQL", "source": "guess"}}}), "D3"))

    def test_unknown_id_fails(self):
        self.assertTrue(mention(check(ans("ZZ99", "x")), "ZZ99"))

    def test_single_must_be_string_and_multi_must_be_list(self):
        multi = next(q for q in REAL if q["type"] == "multi")
        single = next(q for q in REAL if q["type"] == "single" and q["id"] != "B11")
        self.assertTrue(mention(check(ans(single["id"], [single["options"][0]])), single["id"]))
        self.assertTrue(mention(check(ans(multi["id"], multi["options"][0])), multi["id"]))
        self.assertEqual(check(ans(multi["id"], [multi["options"][0]])), [])

    def test_other_needs_text(self):
        bad = {"answers": {"D3": {"value": "Other", "source": "user"}}}
        good = {"answers": {"D3": {"value": "Other", "other": "CockroachDB", "source": "user"}}}
        self.assertTrue(mention(check(bad), "D3"))
        self.assertEqual(check(good), [])

    def test_text_question_takes_any_nonempty_string(self):
        self.assertEqual(check(ans("A1", "Acme portal")), [])
        self.assertTrue(mention(check(ans("A1", "  ")), "A1"))

    def test_b11_yes_needs_its_answers(self):
        profile = ans("R1", "No, write them now (grill-me / to-prd)", "B11", "Yes, use the defaults")
        problems = check(profile)
        needed = [
            q["id"]
            for q in REAL
            if q.get("b11_default")
            and q["id"] not in ("I5", "H8", "I4")
            and qn.evaluate(q.get("ask_if", "always"), qn.confirmed_answers(profile))
        ]
        self.assertTrue(needed)
        for qid in needed:
            self.assertTrue(mention(problems, qid), qid)
        self.assertFalse(mention(problems, "I5"))
        self.assertFalse(mention(problems, "H8"))
        self.assertFalse(mention(problems, "I4"))  # no_default ids are asked, never required as B11 defaults

    def test_b11_yes_passes_when_all_answered(self):
        profile = ans("R1", "No, write them now (grill-me / to-prd)", "B11", "Yes, use the defaults")
        for q in REAL:
            if (
                q.get("b11_default")
                and q["id"] not in ("I5", "H8", "I4")
                and qn.evaluate(q.get("ask_if", "always"), qn.confirmed_answers(profile))
            ):
                profile["answers"][q["id"]] = {"value": q["default"] if q["type"] != "multi" else [q["options"][0]], "source": "default"}
        self.assertEqual([p for p in check(profile) if "B11" in p], [])

    def test_unconfirmed_prd_b11_yes_does_not_require_house_defaults(self):
        profile = ans("R1", "No, write them now (grill-me / to-prd)")
        profile["answers"]["B11"] = {"value": "Yes, use the defaults", "source": "prd", "quote": "use the usual setup"}
        self.assertFalse([x for x in check(profile) if "B11 is Yes" in x], check(profile))

    def test_other_inside_a_multi_answer_with_text_passes(self):
        multi = next(q for q in REAL if q["type"] == "multi" and q["id"] == "G1")
        good = {"answers": {"G1": {"value": [multi["options"][0], "Other"], "other": "SOC 2", "source": "user"}}}
        self.assertEqual(check(good), [])
        bad = {"answers": {"G1": {"value": [multi["options"][0], "Other"], "source": "user"}}}
        self.assertTrue(mention(check(bad), "G1"))


def complete_profile():
    """Every due question answered by the person (first option), walking the engine; B7 = No, B11 = No."""
    profile = {"answers": {}, "extra_questions": [{"question": "q", "answer": "a", "prd_ref": "1"}]}
    picks = {"B7": "No, ask me the questions", "B11": "No, ask me", "R1": "Yes, a PRD / requirement doc"}
    for _ in range(300):
        step = qn.next_step(REAL, profile, REAL_DEFAULTS)
        if "done" in step:
            # SKILL.md Step 6 writes the never-asked defaults (references/profile.md)
            for qid, value in qn.unasked_defaults(REAL, profile, REAL_DEFAULTS).items():
                profile["answers"][qid] = {"value": value, "source": "default"}
            return profile
        for f in step.get("fill", []):
            profile["answers"][f["id"]] = {"value": f["value"], "source": "implied"}
        for q in step.get("screen", {}).get("questions", []):
            value = picks.get(q["id"]) or (q["options"][0] if q["options"] else "text")
            profile["answers"][q["id"]] = {"value": [value] if q["multi"] else value, "source": "user"}
            if q["asked_with"]:
                profile["answers"][q["id"]]["asked_with"] = q["asked_with"]
    raise AssertionError("walk did not finish")


class ReadyCheckTest(unittest.TestCase):
    def test_complete_profile_is_ready(self):
        self.assertEqual(qn.check_profile(REAL, complete_profile(), REAL_DEFAULTS, ready=True), [])

    def test_unconfirmed_prefill_is_not_ready(self):
        profile = complete_profile()
        profile["answers"]["A3"]["source"] = "prd"
        profile["answers"]["A3"]["quote"] = "a web app"
        problems = qn.check_profile(REAL, profile, REAL_DEFAULTS, ready=True)
        self.assertIn("A3: PRD pre-fill not confirmed", problems)
        self.assertEqual(qn.check_profile(REAL, profile, REAL_DEFAULTS), [])  # a draft may hold pre-fills
        profile["answers"]["A3"]["confirmed"] = True
        self.assertEqual(qn.check_profile(REAL, profile, REAL_DEFAULTS, ready=True), [])

    def test_a_never_asked_default_must_be_in_the_profile(self):
        """#106: `check --ready` passed with D16 left out; only `summary` showed it."""
        profile = complete_profile()
        missing = next(
            qid for qid, a in profile["answers"].items() if a["source"] == "default" and REAL_BY_ID[qid].get("ask_if") == "never"
        )
        del profile["answers"][missing]
        self.assertEqual(
            qn.unasked_defaults(REAL, profile, REAL_DEFAULTS),
            {missing: REAL_DEFAULTS["unasked"].get(missing) or REAL_BY_ID[missing]["default"]},
        )
        self.assertEqual(qn.unasked_defaults(REAL, complete_profile(), REAL_DEFAULTS), {})

    def test_due_question_is_not_ready(self):
        profile = complete_profile()
        del profile["answers"]["A1"]
        problems = qn.check_profile(REAL, profile, REAL_DEFAULTS, ready=True)
        self.assertIn("A1: still to ask", problems)
        self.assertEqual(qn.check_profile(REAL, profile, REAL_DEFAULTS), [])

    def test_architect_answers_stop_counting_when_b7_is_no(self):
        # A B7 change to "No" at the summary: the proposal's answers no longer count and are asked again.
        profile = complete_profile()
        profile["answers"]["D3"]["source"] = "architect"
        problems = qn.check_profile(REAL, profile, REAL_DEFAULTS, ready=True)
        self.assertIn("D3: still to ask", problems)
        self.assertIn("D3", [q["id"] for q in qn.due_questions(REAL, profile, REAL_DEFAULTS)])

    def test_architect_answers_count_when_b7_is_yes(self):
        p = ans("B7", "Yes, propose it")
        p["answers"]["D3"] = {"value": "PostgreSQL", "source": "architect"}
        self.assertIn("D3", qn.confirmed_answers(p))
        p["answers"]["B7"]["value"] = "No, ask me the questions"
        self.assertNotIn("D3", qn.confirmed_answers(p))

    def test_approved_status_applies_the_ready_rules(self):
        profile = complete_profile()
        profile.update({"status": "approved", "approved_by": "Lee", "approved_at": "2026-12-24"})
        self.assertEqual(qn.check_profile(REAL, profile, REAL_DEFAULTS), [])
        del profile["answers"]["A1"]
        profile["answers"]["A3"]["source"] = "prd"
        problems = qn.check_profile(REAL, profile, REAL_DEFAULTS)
        self.assertIn("A1: still to ask", problems)
        self.assertIn("A3: PRD pre-fill not confirmed", problems)

    def test_retired_question_ids_are_ignored_not_errors(self):
        # M2 and M3 were removed (ADR 0008); profiles written before that still check and generate.
        profile = complete_profile()
        profile.update({"status": "approved", "approved_by": "Lee", "approved_at": "2026-12-24"})
        profile["answers"]["M2"] = {"value": "Weekly", "source": "user"}
        profile["answers"]["M3"] = {"value": "Slack channel", "source": "user"}
        self.assertEqual(qn.check_profile(REAL, profile, REAL_DEFAULTS), [])
        self.assertNotIn("M2", qn.confirmed_answers(profile))
        self.assertTrue(qn.RETIRED_IDS.isdisjoint(q["id"] for q in REAL))

    def test_unknown_ids_that_were_never_questions_still_fail(self):
        profile = complete_profile()
        profile["answers"]["ZZ9"] = {"value": "x", "source": "user"}
        self.assertIn("ZZ9: not a question in the questionnaire", qn.check_profile(REAL, profile, REAL_DEFAULTS))


class SummaryTest(unittest.TestCase):
    def test_summary_groups_by_source_and_lists_not_asked(self):
        profile = {
            "answers": {
                "A1": {"value": "Acme portal", "source": "user"},
                "D3": {"value": "PostgreSQL", "source": "architect"},
                "R1": {"value": "No, write them now (grill-me / to-prd)", "source": "prd", "confirmed": True},
                "I5": {"value": "Linear", "source": "default"},
            }
        }
        s = qn.summary(REAL, profile, REAL_DEFAULTS)
        self.assertEqual(set(s), {"you", "prd", "architect", "default", "implied", "not_asked", "unanswered_due", "repos", "warnings"})
        self.assertEqual([e["id"] for e in s["you"]], ["A1"])
        self.assertEqual(s["you"][0]["value"], "Acme portal")
        self.assertIn("question", s["you"][0])
        self.assertEqual([e["id"] for e in s["architect"]], ["D3"])
        self.assertEqual([e["id"] for e in s["prd"]], ["R1"])
        self.assertEqual([e["id"] for e in s["default"]], ["I5"])
        never = [q["id"] for q in REAL if q.get("ask_if") == "never" and not q.get("applies_if")]
        self.assertEqual([e["id"] for e in s["not_asked"]], never)
        self.assertTrue(s["unanswered_due"])
        self.assertNotIn("A1", s["unanswered_due"])

    def test_not_asked_value_falls_back_to_default_then_house_unasked(self):
        s = qn.summary(REAL, {}, REAL_DEFAULTS)
        by_id = {e["id"]: e["value"] for e in s["not_asked"]}
        self.assertTrue(by_id)
        for q in REAL:
            if q["id"] not in by_id:
                continue
            expected = q.get("default") or REAL_DEFAULTS["unasked"].get(q["id"])
            self.assertEqual(by_id[q["id"]], expected, q["id"])

    def test_not_asked_prefers_profile_value(self):
        qid = next(q["id"] for q in REAL if q.get("ask_if") == "never" and not q.get("applies_if"))
        s = qn.summary(REAL, {"answers": {qid: {"value": "custom"}}}, REAL_DEFAULTS)
        self.assertEqual({e["id"]: e["value"] for e in s["not_asked"]}[qid], "custom")

    def test_never_asked_default_is_listed_once(self):
        # #95 item 3: a never-asked answer written by the loop (source: default) was listed under both headings
        qid = next(q["id"] for q in REAL if q.get("ask_if") == "never" and not q.get("applies_if"))
        default = next(q["default"] for q in REAL if q["id"] == qid)
        s = qn.summary(REAL, {"answers": {qid: {"value": default, "source": "default"}}}, REAL_DEFAULTS)
        self.assertIn(qid, [e["id"] for e in s["default"]])
        self.assertNotIn(qid, [e["id"] for e in s["not_asked"]])

    def test_platform_defaults_are_listed_only_for_platform_apps(self):
        # #95 item 3: Shopify (P12) and store-review (P5) defaults were listed for a standalone web app
        standalone = qn.summary(REAL, ans("A12", ["Standalone (our own web / mobile app)"]), REAL_DEFAULTS)
        self.assertFalse({"P4", "P5", "P12"} & {e["id"] for e in standalone["not_asked"]})
        shopify = qn.summary(REAL, ans("A12", ["Shopify app"]), REAL_DEFAULTS)
        self.assertTrue({"P4", "P5", "P12"} <= {e["id"] for e in shopify["not_asked"]})
        slack = qn.summary(REAL, ans("A12", ["Slack app"]), REAL_DEFAULTS)
        self.assertNotIn("P12", {e["id"] for e in slack["not_asked"]})
        # #103: Step 6 had already written P12 with source default, so it was listed under the house defaults
        written = ans("A12", ["Standalone (our own web / mobile app)"])
        written["answers"]["P12"] = {"value": ["Session token auth, expiring offline tokens"], "source": "default"}
        s = qn.summary(REAL, written, REAL_DEFAULTS)
        self.assertNotIn("P12", {e["id"] for key in ("default", "not_asked") for e in s[key]})

    def test_summary_shows_the_typed_text_not_other(self):
        # #95 item 2: F4 showed "Other"; the detail typed with a listed choice was hidden too
        profile = {
            "answers": {
                "F4": {"value": "Other", "other": "dev + demo + prod", "source": "user"},
                "I3": {"value": "Stack defaults (the language's usual formatter and linter)", "other": "ruff", "source": "default"},
                "A9": {"value": ["India", "Other"], "other": "Canada", "source": "user"},
            }
        }
        s = qn.summary(REAL, profile, REAL_DEFAULTS)
        you = {e["id"]: e["value"] for e in s["you"]}
        self.assertEqual(you["F4"], "Other: dev + demo + prod")
        self.assertEqual(you["A9"], ["India", "Other: Canada"])
        self.assertEqual(
            {e["id"]: e["value"] for e in s["default"]}["I3"], "Stack defaults (the language's usual formatter and linter) (ruff)"
        )
        self.assertNotIn(": Other\n", qn.format_summary(s))


class Issue95EngineTest(unittest.TestCase):
    def test_text_prefill_is_shown(self):
        # #95 item 1: a text question has no options, so its pre-fill was dropped as "not fitting"
        profile = {"answers": {"A1": {"value": "Todo app", "source": "prd", "quote": "a todo app"}}}
        q = next(q for q in REAL if q["id"] == "A1")
        built = qn.build_question(q, profile, REAL_DEFAULTS)
        self.assertEqual(built["prefill"], "Todo app")
        self.assertEqual(built["quote"], "a todo app")

    def test_multi_choice_default_is_recommended(self):
        # #95 item 4: A9, F12 and M4 have no house list, so their questionnaire default was lost
        by_id = {q["id"]: q for q in REAL}
        self.assertEqual(qn.recommended_for(by_id["A9"], REAL_DEFAULTS), ["India"])
        self.assertEqual(qn.recommended_for(by_id["F12"], REAL_DEFAULTS), ["Mailpit (email)", "SeaweedFS S3 (file storage)"])
        self.assertEqual(
            qn.recommended_for(by_id["M4"], REAL_DEFAULTS),
            ["Tasks done / in progress / blocked per phase", "Estimate vs actual", "Acceptance criteria passed"],
        )

    def test_multi_choice_default_that_is_not_made_of_options_is_not_recommended(self):
        q = {"id": "X1", "type": "multi", "options": ["a", "b"], "default": "a, and something else"}
        self.assertIsNone(qn.recommended_for(q, {}))

    def test_unasked_defaults_are_never_asked(self):
        # #95 item 5: A17, D15, F15, G9, K4 and M5 were listed as never asked, yet the questionnaire asks them
        by_id = {q["id"]: q for q in REAL}
        for qid in REAL_DEFAULTS["unasked"]:
            self.assertEqual(by_id[qid].get("ask_if"), "never", qid)


class NoDeployWarningTest(unittest.TestCase):
    """#152 point 4: before approval, a cloud host with apps that get no image says it gets no deploy workflow."""

    SERVICES = "docker-compose for services only (DB, cache), apps run natively"

    def answers(self, f2, f11):
        return {"F2": {"value": f2, "source": "user"}, "F11": {"value": f11, "source": "user"}}

    def test_services_only_on_a_cloud_warns(self):
        warnings = qn.approval_warnings(self.answers("AWS", self.SERVICES))
        self.assertEqual(len(warnings), 1)
        self.assertIn("No deploy workflow", warnings[0])
        self.assertIn(self.SERVICES, warnings[0])
        self.assertIn("Dockerfile per app + docker-compose for the full stack", warnings[0])

    def test_no_docker_on_a_cloud_warns_too(self):
        self.assertEqual(len(qn.approval_warnings(self.answers("GCP", "No Docker"))), 1)

    def test_a_dockerfile_per_app_or_no_cloud_does_not_warn(self):
        self.assertEqual(qn.approval_warnings(self.answers("AWS", "Dockerfile per app + docker-compose for the full stack")), [])
        self.assertEqual(qn.approval_warnings(self.answers("Not yet (local only)", self.SERVICES)), [])
        self.assertEqual(qn.approval_warnings({}), [])

    def test_the_clouds_are_the_ones_deploy_generates_for(self):
        sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))
        import deploy  # noqa: PLC0415

        self.assertEqual(set(qn.DEPLOY_CLOUDS), set(deploy.CLOUDS))

    def test_the_image_option_is_f11s_own_text(self):
        # Option text is copied, never paraphrased (CLAUDE.md): the warning names F11's real option.
        f11 = next(q for q in REAL if q["id"] == "F11")
        self.assertIn(qn.IMAGE_PER_APP, f11["options"])

    def test_another_ci_platform_names_n1_not_f11(self):
        # #176: deploy.py generates deploy workflows only for GitHub Actions; F11 is not the reason then.
        answers = self.answers("AWS", "Dockerfile per app + docker-compose for the full stack")
        answers["N1"] = {"value": "GitLab CI", "source": "user"}
        warnings = qn.approval_warnings(answers)
        self.assertEqual(len(warnings), 1)
        self.assertIn("N1 (GitLab CI)", warnings[0])
        self.assertNotIn("F11", warnings[0])

    def test_a_mobile_app_still_warns_for_its_backend(self):
        # PR #182 review: generate.py always makes a backend part, and B4 is skipped for a monolith or an accepted
        # architecture, so no web app and no B4 still leaves a backend that F11 gives no image.
        answers = self.answers("AWS", self.SERVICES)
        answers["C1"] = {"value": "No", "source": "user"}
        answers["E1"] = {"value": "Yes", "source": "user"}
        answers["B1"] = {"value": "Monolith (FE + BE together)", "source": "user"}
        warnings = qn.approval_warnings(answers)
        self.assertEqual(len(warnings), 1)
        self.assertIn("F11", warnings[0])

    def test_the_summary_prints_it(self):
        data = {"repos": [], "unanswered_due": [], "warnings": ["No deploy workflow: x"]}
        self.assertIn("Before you approve:\n  No deploy workflow: x", qn.format_summary(data))


class CheckSummaryCliTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPTS / "questionnaire.py"), *args], capture_output=True, text=True)

    def test_check_good_exits_zero(self):
        r = self.run_cli("check", "--profile", str(FIXTURES / "profile-good.yaml"))
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_check_bad_exits_one_and_prints_problems(self):
        r = self.run_cli("check", "--profile", str(FIXTURES / "profile-bad.yaml"))
        self.assertEqual(r.returncode, 1)
        for qid in ("D3", "D1", "ZZ99", "approved_by"):
            self.assertIn(qid, r.stdout)

    def test_check_ready_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project-profile.yaml"
            profile = complete_profile()
            path.write_text(yaml.safe_dump(profile), encoding="utf-8")
            self.assertEqual(self.run_cli("check", "--ready", "--profile", str(path)).returncode, 0)
            del profile["answers"]["A1"]
            path.write_text(yaml.safe_dump(profile), encoding="utf-8")
            r = self.run_cli("check", "--ready", "--profile", str(path))
            self.assertEqual((r.returncode, r.stdout), (1, "A1: still to ask\n"))
            self.assertEqual(self.run_cli("check", "--profile", str(path)).returncode, 0)

    def test_check_ready_needs_the_never_asked_defaults(self):
        """#106: `check --ready` passed with a never-asked default missing; plain `check` still accepts it."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project-profile.yaml"
            profile = complete_profile()
            missing = next(q for q, a in profile["answers"].items() if a["source"] == "default" and REAL_BY_ID[q].get("ask_if") == "never")
            del profile["answers"][missing]
            path.write_text(yaml.safe_dump(profile), encoding="utf-8")
            r = self.run_cli("check", "--ready", "--profile", str(path))
            self.assertEqual(
                (r.returncode, r.stdout), (1, f"{missing}: never asked, so its default must be in the profile (source: default)\n")
            )
            self.assertEqual(self.run_cli("check", "--profile", str(path)).returncode, 0)

    def test_summary_prints_none_for_a_missing_value(self):
        text = qn.format_summary(
            {
                "you": [{"id": "A1", "question": "Project name", "value": None}],
                "prd": [],
                "architect": [],
                "default": [],
                "not_asked": [],
                "unanswered_due": [],
            }
        )
        self.assertIn("A1 Project name: (none)", text)
        self.assertNotIn("None", text)

    def test_summary_repo_line_leaves_out_missing_kind_or_stack(self):
        empty = {key: [] for key, _ in qn.SUMMARY_HEADINGS}
        out = qn.format_summary(
            {
                **empty,
                "unanswered_due": [],
                "repos": [
                    {"name": "a", "kind": "backend", "abs_path": "/w/a"},
                    {"name": "b", "abs_path": "/w/b"},
                    {"name": "c", "kind": "web", "stack": "Next.js (React)", "abs_path": "/w/c"},
                ],
            }
        )
        self.assertNotIn("None", out)
        self.assertIn("  a (backend): /w/a", out)
        self.assertIn("  b: /w/b", out)
        self.assertIn("  c (web, Next.js (React)): /w/c", out)

    def test_summary_shows_absolute_repo_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve() / "work space"
            ws.mkdir()
            profile = yaml.safe_load((FIXTURES / "profile-good.yaml").read_text(encoding="utf-8"))
            profile["repos"] = [
                {"name": "shop-api", "kind": "backend", "stack": "FastAPI", "path": "shop-api"},
                {"name": "shop-web", "kind": "web", "stack": "Next.js (React)", "path": "shop-web"},
            ]
            path = ws / "project-profile.yaml"
            path.write_text(yaml.safe_dump(profile), encoding="utf-8")
            r = self.run_cli("summary", "--profile", str(path))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Repos", r.stdout)
            for name in ("shop-api", "shop-web"):
                self.assertIn(str(ws / name), r.stdout)
            j = json.loads(self.run_cli("summary", "--profile", str(path), "--json").stdout)
            self.assertEqual([e["abs_path"] for e in j["repos"]], [str(ws / "shop-api"), str(ws / "shop-web")])
            # run from elsewhere with a relative profile path: still the workspace's absolute path
            rel = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "questionnaire.py"), "summary", "--profile", "project-profile.yaml"],
                capture_output=True,
                text=True,
                cwd=ws,
            )
            self.assertIn(str(ws / "shop-api"), rel.stdout)

    def test_summary_without_repos_says_they_come_before_approval(self):
        r = self.run_cli("summary", "--profile", str(FIXTURES / "profile-good.yaml"))
        self.assertIn("Repos", r.stdout)
        self.assertIn("(none yet)", r.stdout)

    def test_summary_text_and_json(self):
        good = str(FIXTURES / "profile-good.yaml")
        r = self.run_cli("summary", "--profile", good)
        self.assertEqual(r.returncode, 0, r.stderr)
        for head in ("You", "From the PRD", "From the architect", "House defaults", "Defaults, not asked"):
            self.assertIn(head, r.stdout)
        j = json.loads(self.run_cli("summary", "--profile", good, "--json").stdout)
        self.assertEqual([e["id"] for e in j["architect"]], ["D1", "D3"])


class QuestionNoteTest(unittest.TestCase):
    """#113: a question's `note` travels on its screen; G1's says the settings do not make a product compliant."""

    def test_g1_screen_carries_the_not_legal_advice_note(self):
        qs = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
        g1 = next(q for q in qs if q["id"] == "G1")
        screen = qn.build_question(g1, {}, {}, {q["id"]: q for q in qs})
        self.assertIn("not legal advice", screen["note"])
        self.assertIn("do not make your product compliant", screen["note"])

    def test_a12_screen_says_which_platforms_are_built(self):
        """#167 (option A): the platform options stay, and A12 says only Shopify has a starter."""
        qs = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
        a12 = next(q for q in qs if q["id"] == "A12")
        note = qn.build_question(a12, {}, {}, {q["id"]: q for q in qs})["note"]
        self.assertIn("Shopify has a starter", note)
        self.assertIn("does not build the app yet", note)

    def test_the_a12_screen_next_returns_carries_its_note(self):
        """#176: the screen `questionnaire.py next` gives the skill, not only build_question, holds A12's note."""
        profile = {"answers": {}}
        for _ in range(60):
            step = qn.next_step(REAL, profile, REAL_DEFAULTS)
            self.assertNotIn("done", step, "A12 was never asked")
            self.assertIn("screen", step, f"not a question screen: {list(step)}")
            questions = step["screen"]["questions"]
            a12 = next((q for q in questions if q["id"] == "A12"), None)
            if a12:
                self.assertIn("Shopify has a starter", a12["note"])
                return
            for q in questions:
                value = q["recommended"] or (q["options"][0] if q["options"] else "x")
                profile["answers"][q["id"]] = {"value": value, "source": "user"}
        self.fail("A12 not reached in 60 screens")

    def test_a_question_without_a_note_has_none(self):
        qs = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
        a1 = next(q for q in qs if q["id"] == "A1")
        self.assertIsNone(qn.build_question(a1, {}, {}, {q["id"]: q for q in qs})["note"])


if __name__ == "__main__":
    unittest.main()
