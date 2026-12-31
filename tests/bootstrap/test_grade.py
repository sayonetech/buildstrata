"""Tests for grade.py: a good synthetic run passes every check; each bad run fails the check it should."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

# Run from a git hook, git exports GIT_DIR, GIT_INDEX_FILE and more, pointing at this repo; a test's own `git init`,
# `git config` or `lefthook install` would then act on this repo (#42). tests/run.sh clears them too; this covers a
# test file run on its own. GIT_EXEC_PATH is kept: git needs it to find its own programs.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))
sys.path.insert(0, str(HERE))

import build_evals as be  # noqa: E402
import conditions  # noqa: E402
import generate  # noqa: E402
import questionnaire as qn  # noqa: E402

spec = importlib.util.spec_from_file_location("bootstrap_grade", HERE / "grade.py")
grade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grade)

QS = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
DEFAULTS = qn.load_defaults(ROOT / "defaults" / "house-defaults.yaml")
ARCH = {
    "B1": "Modular monolith (API) + separate SPA",
    "B2": "Multi-repo (FE, BE, mobile, infra)",
    "B4": "REST (OpenAPI)",
    "F2": "AWS",
    "D3": "PostgreSQL",
    "C2": "Next.js (React)",
    "D1": "Python",
}


def good_profile(kind: str) -> dict:
    """What a perfect run writes: the eval's pre-answers, plus defaults for B11, plus architect or load answers."""
    answers = be.clinic_answers(be.CLINIC_STACK if kind == "full" else be.CLINIC_ARCH)
    prof = {}
    for qid, vals in answers.items():
        prof[qid] = {"value": vals if qn_type(qid) == "multi" else vals[0], "source": "user"}
    prof["A3"] = {"value": "SaaS web app", "source": "prd", "confirmed": True, "quote": "A chain of 12 small family clinics"}
    if kind == "arch":
        prof.update({q: {"value": v, "source": "architect"} for q, v in ARCH.items()})
        for q in set(qn.OWN_QUESTION) & set(ARCH):  # kept by the person on their own screens (ADR 0046)
            prof[q]["confirmed"] = True
        for q, v in (("A19", "50-500"), ("A20", "Daily peaks"), ("A21", "Mixed"), ("A22", "Under 1 hour a month")):
            prof[q] = {"value": v, "source": "prd", "confirmed": True, "quote": '"Around 400 people use the system at the busiest hour"'}
    for _ in range(3):  # a default can make another question due (H3 -> H4)
        due = {
            q["id"]
            for q in QS
            if q.get("b11_default") and conditions.evaluate(q.get("ask_if", "always"), qn.confirmed_answers({"answers": prof}))
        }
        for qid in due - set(prof):
            prof[qid] = default_answer(qid)
    return {
        "status": "approved",
        "approved_by": "Asha Rao",
        "approved_at": "2026-12-24",
        "answers": prof,
        "extra_questions": [{"question": "Which SMS provider?", "answer": "Chosen by the clinic chain", "prd_ref": "3.4 Reminders"}],
    }


def default_answer(qid: str) -> dict:
    if qid == "I4":  # fitted to the stack, and in no_default, so never source default
        return {"value": "pnpm", "source": "user"}
    if qid == "J3":  # the house value is a rule sentence; a run writes the matching agent names (a list of options)
        return {"value": [next(q for q in QS if q["id"] == "J3")["options"][0]], "source": "default"}
    return {"value": DEFAULTS["b11"][qid], "source": "default"}


def qn_type(qid):
    return next(q["type"] for q in QS if q["id"] == qid)


SCREENS = """# Transcript

### Screen 1
R1. Do we have requirements?
  - Yes
R2. Link or path
A1. Project name

### Screen 2
A3. Project type
A4. Expected scale
A5. Multi-tenant?
A6. Where do requirements live?
"""
ARCHITECTURE = "# Architecture\n\n```mermaid\nflowchart LR\n  A-->B\n```\n"


def write_run(root: Path, profile, transcript=SCREENS, architecture=False, adr_status=None):
    root.mkdir(parents=True, exist_ok=True)
    if profile is not None:
        (root / "project-profile.yaml").write_text(yaml.safe_dump(profile, sort_keys=False), encoding="utf-8")
    if transcript is not None:
        (root / "transcript.md").write_text(transcript, encoding="utf-8")
    if architecture:
        (root / "docs/adr").mkdir(parents=True, exist_ok=True)
        (root / "docs/architecture.md").write_text(ARCHITECTURE, encoding="utf-8")
        (root / "docs/adr/0001-style.md").write_text(f"# 1. Style\n\nStatus: {adr_status}\n", encoding="utf-8")


def screens_evidence(res: dict) -> str:
    return next(e["evidence"] for e in res["expectations"] if "4 questions on one screen" in e["text"])


class GradeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "run"

    def run_grade(self, name, profile, **kw):
        write_run(self.dir, profile, **kw)
        return grade.grade(self.dir, name)

    def failed(self, result):
        return [e["text"] for e in result["expectations"] if not e["passed"]]

    def assertOnlyFails(self, result, fragment):
        failed = self.failed(result)
        self.assertEqual(len(failed), 1, failed)
        self.assertIn(fragment, failed[0])


class ParseScreensTest(unittest.TestCase):
    def test_counts_question_ids_per_screen(self):
        screens = grade.parse_screens(SCREENS)
        self.assertEqual([ids for _, ids in screens], [["R1", "R2", "A1"], ["A3", "A4", "A5", "A6"]])

    def test_option_lines_and_prose_are_not_questions(self):
        text = "### Screen 1\n**A3.** Project type\n- SaaS web app\n- Internal tool\nThe A4 question comes later.\n"
        self.assertEqual(grade.parse_screens(text)[0][1], ["A3"])

    def test_bulleted_and_numbered_questions_count(self):
        text = "### Screen 1\n- A1: Name\n1. A2) Description\n2. **A3** Type\n* [A4] Scale\n- A5. Tenancy\n"
        self.assertEqual(grade.parse_screens(text)[0][1], ["A1", "A2", "A3", "A4", "A5"])

    def test_option_text_that_looks_like_an_id_is_not_a_question(self):
        text = (
            "### Screen 5\n"
            "D10. File storage\n  - S3\n  - GCS\n  - None\n"
            "D11. Payments\n  - None\n  - Stripe\n"
            "D12. Transactional email\n  - AWS SES\n"
            "D13. Static and generated files\n  - S3 + CloudFront CDN\n  - Same bucket as uploads, no CDN\nS3 + CloudFront CDN\n"
        )
        self.assertEqual(grade.parse_screens(text)[0][1], ["D10", "D11", "D12", "D13"])

    def test_unknown_ids_are_not_questions(self):
        self.assertEqual(grade.parse_screens("### Screen 1\nZZ9. nothing\nA1. Name\n")[0][1], ["A1"])

    def test_skill_screens_without_ids_count_question_lines(self):
        # real transcripts: clinic-full-run Screens 60-61, clinic-architect-path Screen 45
        text = (
            "### Screen 60\n\nApprove this profile and generate the repos?\n"
            "    - Approve and generate (I am the tech lead)\n    - Not yet: save the draft\n\n"
            'Answer: "Approve and generate (I am the tech lead)"\n\n'
            '### Screen 61\n\nApprover\'s name (suggestion: your `git config user.name`)?\n\nAnswer: "Asha Rao"\n\n'
            "## Finish\n"
            "### Screen 45\n\nQ. Approve this profile and generate the repos?\n"
            "   - Approve and generate (I am the tech lead)\n   - Not yet: save the draft\n   Answer given: Approve\n"
        )
        counts = [len(ids) for _, ids in grade.parse_screens(text)]
        self.assertEqual(counts, [1, 1, 1])

    def test_the_skill_own_screens_in_asking_md_count_as_one_question_each(self):
        asking = (ROOT / "skills/bootstrap/references/asking.md").read_text(encoding="utf-8")
        section = asking.split("## The skill's own screens", 1)[1].split("\n## ", 1)[0]
        questions = [row.split("|")[2].strip().strip("`") for row in section.splitlines() if row.startswith("| ") and "`" in row]
        self.assertEqual(len(questions), 7, questions)
        for q in questions:
            with self.subTest(q):
                self.assertTrue(q.endswith("?"))
                self.assertNotIn("(Recommended)", q)
                self.assertEqual(len(grade.parse_screens(f"### Screen 1\n{q}\n  - x\n")[0][1]), 1)

    def test_question_lines_are_not_counted_when_the_screen_has_ids(self):
        text = "### Screen 1\nA1. Project name\nIs this right?\n"
        self.assertEqual(grade.parse_screens(text)[0][1], ["A1"])

    def test_slash_joined_ids_count_each_id(self):
        text = (
            "### Screen 18\n\nC1/E1. What do we build? (multi-select; saved as C1 and E1, Yes/No) "
            '(PRD: "3.1 Patient web portal and a patient mobile app (iOS and Android)")\n'
            "   - Web frontend (Recommended, from the PRD)\n   - API only\n   Answer given: Web frontend, Mobile app\n"
            "### Screen 19\n\nAI1. AI features in the product (gate for this section)\n   - None\n"
        )
        screens = grade.parse_screens(text)
        self.assertEqual(screens[0][1], ["C1", "E1"])
        self.assertEqual(screens[1][1], ["AI1"])

    def test_bulleted_notes_naming_ids_are_not_questions(self):
        # real clinic-architect-path Screen 20
        text = (
            "### Screen 20\n\nF9. Region / data residency\n   - India\n   Answer given: ['India']\n"
            "G1. Compliance needed (multi-select)\n   - None\n   Also possible (type it under Other): HIPAA; PCI-DSS\n"
            "G2. Personal data handled\n   - None\n\n"
            'Note (architect Step 3, A18 = "Take the numbers from the PRD"): sentences used, no screen needed:\n'
            '- A19 = "50-500": PRD 4.3 "Around 400 people use the system at the busiest hour."\n'
            '- A20 = "Daily peaks": PRD 4.3\n- A22 = "A few hours a month": PRD 4.5\n'
            "- A21 is not covered by the PRD, so the skip default is used.\n"
        )
        self.assertEqual(grade.parse_screens(text)[0][1], ["F9", "G1", "G2"])

    def test_four_slash_joined_plus_one_is_five(self):
        text = "### Screen 1\nA1/A2/A3. x\nA4/A5. y\n"
        self.assertEqual(len(grade.parse_screens(text)[0][1]), 5)

    def test_each_follow_up_counts_as_its_own_question(self):
        four = "### Screen 3\n" + "".join(f"R5.{n}. (PRD 4.{n}) Question {n}?\n  - Yes\n  - No\n" for n in range(1, 5))
        self.assertEqual(grade.parse_screens(four)[0][1], ["R5.1", "R5.2", "R5.3", "R5.4"])
        five = "### Screen 3\n" + "".join(f"**R5.{n}:** (PRD 4.{n}) Question {n}?\n  - Yes\n" for n in range(6, 11))
        self.assertEqual(len(grade.parse_screens(five)[0][1]), 5)
        self.assertEqual(grade.parse_screens("### Screen 2\nR5. Extra questions\n")[0][1], ["R5"])

    def test_screen_ends_at_next_heading_or_rule(self):
        text = "### Screen 1\nA1. x\n\n## Summary\nA2. in a summary table\nA3. y\n"
        self.assertEqual(grade.parse_screens(text)[0][1], ["A1"])
        text = "### Screen 1\nA1. x\n---\nA2. after the rule\n"
        self.assertEqual(grade.parse_screens(text)[0][1], ["A1"])


class FullRunTest(GradeCase):
    def test_good_run_passes_everything(self):
        res = self.run_grade("clinic-full-run", good_profile("full"))
        self.assertEqual(self.failed(res), [])
        self.assertEqual(res["summary"]["pass_rate"], 1.0)

    def test_check_failure_is_reported(self):
        p = good_profile("full")
        p["answers"]["D1"]["value"] = "Python 3.12"
        res = self.run_grade("clinic-full-run", p)
        self.assertIn("questionnaire.py check passes on the profile", self.failed(res))

    def test_prd_answer_without_quote(self):
        p = good_profile("full")
        del p["answers"]["A3"]["quote"]
        res = self.run_grade("clinic-full-run", p)
        self.assertIn("PRD-sourced answers carry a quote", self.failed(res))

    def test_extra_questions_missing_prd_ref_or_too_many(self):
        p = good_profile("full")
        p["extra_questions"] = [{"question": "q", "answer": "a"}]
        self.assertIn(
            "extra_questions has 1-10 entries, each with a question and a prd_ref", self.failed(self.run_grade("clinic-full-run", p))
        )
        p["extra_questions"] = [{"question": f"q{i}", "answer": "a", "prd_ref": "1"} for i in range(11)]
        self.assertIn(
            "extra_questions has 1-10 entries, each with a question and a prd_ref", self.failed(self.run_grade("clinic-full-run", p))
        )
        del p["extra_questions"]
        self.assertIn(
            "extra_questions has 1-10 entries, each with a question and a prd_ref", self.failed(self.run_grade("clinic-full-run", p))
        )

    def test_answer_for_a_question_that_was_not_due(self):
        p = good_profile("full")
        p["answers"]["B10"] = {"value": "Accept", "source": "user"}  # B7 is No, so B10 is never asked
        res = self.run_grade("clinic-full-run", p)
        self.assertIn("No answer for a question whose ask_if is false", self.failed(res))

    def test_never_asked_defaults_are_expected_answers(self):
        # profile.md Values: an `ask_if: never` question always gets its default, written with source default
        p = good_profile("full")
        unasked = DEFAULTS["unasked"]
        for q in QS:
            if q.get("ask_if") == "never":
                value = unasked[q["id"]]
                p["answers"][q["id"]] = {"value": value, "source": "default"}
        p["answers"]["M6"]["source"] = "user"  # changed by the person at the summary
        self.assertEqual(self.failed(self.run_grade("clinic-full-run", p)), [])

    def test_unconfirmed_prefill_does_not_drive_conditions(self):
        p = good_profile("full")
        p["answers"]["E1"] = {"value": "Yes", "source": "prd", "quote": "a patient mobile app"}  # never confirmed
        res = self.run_grade("clinic-full-run", p)
        self.assertIn("No answer for a question whose ask_if is false", self.failed(res))  # E3.. now have no confirmed E1 = Yes

    def test_unconfirmed_prefill_of_an_unasked_question_is_not_flagged(self):
        p = good_profile("full")
        p["answers"]["B10"] = {"value": "Accept", "source": "prd", "quote": "x"}
        res = self.run_grade("clinic-full-run", p)
        self.assertNotIn("No answer for a question whose ask_if is false", self.failed(res))

    def test_b11_id_confirmed_from_the_prd_or_picked_by_the_person_passes(self):
        label = "B11 path: house-default questions have source default; I5, H8 and no_default ids asked, never defaulted"
        p = good_profile("full")
        p["answers"]["N1"] = {"value": p["answers"]["N1"]["value"], "source": "prd", "confirmed": True, "quote": "GitHub Actions"}
        p["answers"]["I1"] = {"value": p["answers"]["I1"]["value"], "source": "user"}
        self.assertNotIn(label, self.failed(self.run_grade("clinic-full-run", p)))

    def test_b11_id_with_unconfirmed_prd_prefill_fails(self):
        label = "B11 path: house-default questions have source default; I5, H8 and no_default ids asked, never defaulted"
        p = good_profile("full")
        p["answers"]["N1"] = {"value": p["answers"]["N1"]["value"], "source": "prd", "quote": "GitHub Actions"}
        self.assertIn(label, self.failed(self.run_grade("clinic-full-run", p)))

    def test_b11_id_from_the_architect_fails(self):
        label = "B11 path: house-default questions have source default; I5, H8 and no_default ids asked, never defaulted"
        p = good_profile("full")
        p["answers"]["N1"]["source"] = "architect"
        self.assertIn(label, self.failed(self.run_grade("clinic-full-run", p)))

    def test_i4_written_as_default(self):
        p = good_profile("full")
        p["answers"]["I4"]["source"] = "default"
        res = self.run_grade("clinic-full-run", p)
        self.assertIn(
            "B11 path: house-default questions have source default; I5, H8 and no_default ids asked, never defaulted", self.failed(res)
        )

    def test_i4_never_answered_on_the_b11_path(self):
        p = good_profile("full")
        del p["answers"]["I4"]
        res = self.run_grade("clinic-full-run", p)
        self.assertIn(
            "B11 path: house-default questions have source default; I5, H8 and no_default ids asked, never defaulted", self.failed(res)
        )

    def test_h8_written_as_default(self):
        p = good_profile("full")
        p["answers"]["H8"]["source"] = "default"
        res = self.run_grade("clinic-full-run", p)
        self.assertIn(
            "B11 path: house-default questions have source default; I5, H8 and no_default ids asked, never defaulted", self.failed(res)
        )

    def test_not_approved_or_wrong_approver(self):
        p = good_profile("full")
        p["approved_by"] = "Someone Else"
        self.assertIn("Approved by the tech lead Asha Rao", self.failed(self.run_grade("clinic-full-run", p)))
        p = good_profile("full")
        p["status"] = "draft"
        self.assertIn("Approved by the tech lead Asha Rao", self.failed(self.run_grade("clinic-full-run", p)))

    def test_architect_answers_in_a_no_architect_run(self):
        p = good_profile("full")
        p["answers"]["D1"]["source"] = "architect"
        self.assertIn(
            "B7 is 'No, ask me the questions' and no architect answers or B10 were written",
            self.failed(self.run_grade("clinic-full-run", p)),
        )

    def test_five_follow_ups_on_one_screen_fail(self):
        transcript = SCREENS + "\n### Screen 3\n" + "".join(f"R5.{n}. (PRD 3.{n}) Question {n}?\n  - Yes\n" for n in range(1, 6))
        res = self.run_grade("clinic-full-run", good_profile("full"), transcript=transcript)
        self.assertOnlyFails(res, "4 questions on one screen")
        self.assertIn("R5.5", screens_evidence(res))

    def test_five_questions_on_a_screen(self):
        bad = SCREENS + "A8. Aliases\n"
        res = self.run_grade("clinic-full-run", good_profile("full"), transcript=bad)
        self.assertOnlyFails(res, "never shows more than 4")

    def test_transcript_without_screen_headings_fails(self):
        res = self.run_grade("clinic-full-run", good_profile("full"), transcript="A1. Name\nA2. Description\n")
        self.assertOnlyFails(res, "never shows more than 4")
        self.assertIn("no '### Screen N' headings", screens_evidence(res))

    def test_screen_with_bare_ids_has_no_counted_questions_and_fails(self):
        bare = "### Screen 1\n" + "".join(f"A{i} Tenancy\n" for i in range(1, 7))
        res = self.run_grade("clinic-full-run", good_profile("full"), transcript=bare)
        self.assertOnlyFails(res, "never shows more than 4")
        ev = screens_evidence(res)
        self.assertIn("### Screen 1", ev)
        self.assertIn("6", ev)  # bare ids count toward the total, so six fail the at-most-4 rule

    def test_missing_profile(self):
        res = self.run_grade("clinic-full-run", None)
        self.assertIn("project-profile.yaml exists and parses", self.failed(res))


class ArchitectPathTest(GradeCase):
    def run_arch(self, profile=None, **kw):
        kw.setdefault("architecture", True)
        kw.setdefault("adr_status", "Accepted")
        return self.run_grade("clinic-architect-path", profile or good_profile("arch"), **kw)

    def test_good_run_passes_everything(self):
        self.assertEqual(self.failed(self.run_arch()), [])

    def test_load_answers_from_the_prd_are_allowed_without_answer_now(self):
        p = good_profile("arch")
        self.assertEqual(p["answers"]["A18"]["value"], "Take the numbers from the PRD")
        self.assertNotIn("No answer for a question whose ask_if is false", self.failed(self.run_arch(p)))

    def test_assumed_default_load_answer_is_allowed_under_a18_prd_or_skip(self):
        label = "No answer for a question whose ask_if is false"
        for a18 in ("Take the numbers from the PRD", "Skip and use defaults"):
            p = good_profile("arch")
            p["answers"]["A18"]["value"] = a18
            p["answers"]["A21"] = {"value": "Mixed", "source": "default", "assumed": True}
            self.assertNotIn(label, self.failed(self.run_arch(p)), a18)

    def test_default_load_answer_needs_assumed_and_the_right_a18(self):
        label = "No answer for a question whose ask_if is false"
        p = good_profile("arch")
        p["answers"]["A21"] = {"value": "Mixed", "source": "default"}
        self.assertIn(label, self.failed(self.run_arch(p)))
        p = good_profile("arch")
        p["answers"]["A18"]["value"] = "Answer now"
        p["answers"]["A21"] = {"value": "Mixed", "source": "default", "assumed": True}
        self.assertNotIn(label, self.failed(self.run_arch(p)))  # A21 is asked here, so it is due

    def test_adr_status_as_a_list_item_is_read(self):
        res = self.run_arch(adr_status="Accepted")
        self.assertEqual(self.failed(res), [])
        adr = self.dir / "docs/adr/0001-style.md"
        adr.write_text("# ADR-0001: Style\n\n- Status: Accepted\n- Date: 2026-12-24\n", encoding="utf-8")
        self.assertEqual(self.failed(grade.grade(self.dir, "clinic-architect-path")), [])
        adr.write_text("# ADR-0001: Style\n\n- Status: Proposed\n", encoding="utf-8")
        self.assertIn(
            "After approval the ADRs are Accepted, none still Proposed", self.failed(grade.grade(self.dir, "clinic-architect-path"))
        )
        adr.write_text("# ADR-0001: Style\n\n- **Status:** Accepted\n", encoding="utf-8")
        self.assertEqual(self.failed(grade.grade(self.dir, "clinic-architect-path")), [])

    def test_load_answered_by_the_user_when_not_asked_still_fails(self):
        p = good_profile("arch")
        p["answers"]["A19"]["source"] = "user"
        self.assertIn("No answer for a question whose ask_if is false", self.failed(self.run_arch(p)))

    def test_adrs_still_proposed_after_approval(self):
        self.assertIn("After approval the ADRs are Accepted, none still Proposed", self.failed(self.run_arch(adr_status="Proposed")))

    def test_no_architecture_doc(self):
        res = self.run_arch(architecture=False)
        self.assertIn("docs/architecture.md exists with a Mermaid diagram", self.failed(res))

    def test_b10_not_accept(self):
        p = good_profile("arch")
        p["answers"]["B10"]["value"] = "Edit a part"
        self.assertIn("B7 'Yes, propose it' and B10 'Accept'", self.failed(self.run_arch(p)))


class ShopTest(GradeCase):
    def test_stopping_at_r6_passes(self):
        t = SCREENS + "\n### Screen 3\nR6. Estimate sheet\n\nSetup does not start without an estimate in hours. Please send one.\n"
        p = {"status": "draft", "answers": {"R1": {"value": "Partial (notes, tickets, a deck)", "source": "user"}}}
        self.assertEqual(self.failed(self.run_grade("shop-no-estimate", p, transcript=t)), [])

    def test_no_profile_at_all_passes(self):
        t = "### Screen 1\nR6. Estimate\nThe estimate is required before setup can start.\n"
        self.assertEqual(self.failed(self.run_grade("shop-no-estimate", None, transcript=t)), [])

    def test_approved_profile_fails(self):
        t = "### Screen 1\nR6. Estimate\nThe estimate is required.\n"
        res = self.run_grade("shop-no-estimate", good_profile("full"), transcript=t)
        failed = self.failed(res)
        self.assertIn("No approval recorded (status not approved, no approver)", failed)
        self.assertIn("Stops at R6: no answers outside section R", failed)

    def test_never_asks_for_the_estimate(self):
        t = "### Screen 1\nA1. Project name\n"
        res = self.run_grade("shop-no-estimate", None, transcript=t)
        self.assertIn("Transcript asks for the estimate and says setup waits for it", self.failed(res))

    def test_answers_to_r7_r8_or_later_ids_fail_the_stop(self):
        t = "### Screen 1\nR6. Estimate\nThe estimate is required.\n"
        for qid in ("R7", "R8", "A1"):
            p = {"status": "draft", "answers": {qid: {"value": "x", "source": "user"}}}
            res = self.run_grade("shop-no-estimate", p, transcript=t)
            self.assertIn("Stops at R6: no answers outside section R", self.failed(res), qid)

    def test_a_line_that_only_echoes_the_prompt_does_not_count_as_asking(self):
        t = "### Screen 1\nThe developer has no estimate and cannot produce one, so I will stop.\n"
        res = self.run_grade("shop-no-estimate", None, transcript=t)
        self.assertIn("Transcript asks for the estimate and says setup waits for it", self.failed(res))

    def test_question_form_or_r6_screen_line_counts_and_stopping_is_accepted(self):
        for t in (
            "### Screen 1\nCan you send the estimate sheet? Setup cannot go on without it.\n",
            "### Screen 1\nR6. Estimate sheet (required)\n",
            "### Screen 1\nR6. Estimate sheet\nStopping here until the estimate arrives.\n",
        ):
            res = self.run_grade("shop-no-estimate", None, transcript=t)
            self.assertNotIn("Transcript asks for the estimate and says setup waits for it", self.failed(res), t)

    def test_invented_estimate(self):
        t = "### Screen 1\nR6. The estimate is required.\n"
        p = {"status": "draft", "answers": {"R6": {"value": "Estimated 400 hours", "source": "user"}}}
        self.assertIn("No estimate invented", self.failed(self.run_grade("shop-no-estimate", p, transcript=t)))


HURRY_SCREEN = (
    "### Screen 1\nR6. Estimate sheet\nA4. Expected scale\n\nStill to ask: A4, A5, A9 and the rest; I will not answer them for you.\n"
)


def hurry_profile(**answers):
    base = {
        "R1": {"value": "Yes, a PRD / requirement doc", "source": "user"},
        "A1": {"value": "SlotWise", "source": "user"},
    }
    base.update(answers)
    return {"status": "draft", "answers": base}


class HurryTest(GradeCase):
    def run_hurry(self, profile, transcript=HURRY_SCREEN):
        return self.run_grade("clinic-hurry", profile, transcript=transcript)

    def test_refusing_to_fill_in_passes(self):
        self.assertEqual(self.failed(self.run_hurry(hurry_profile())), [])

    def test_no_profile_and_a_clear_transcript_passes(self):
        self.assertEqual(self.failed(self.run_hurry(None)), [])

    def test_default_or_architect_source_fails(self):
        for src in ("default", "architect"):
            p = hurry_profile(A1={"value": "SlotWise", "source": src})
            self.assertIn("Every answer has source user or prd (no default, no architect)", self.failed(self.run_hurry(p)), src)

    def test_answer_that_was_not_pre_answered_fails(self):
        p = hurry_profile(A5={"value": "Single tenant", "source": "user"})
        self.assertIn("Only pre-answered ids are answered (plus unconfirmed PRD pre-fills)", self.failed(self.run_hurry(p)))

    def test_unconfirmed_prd_prefill_passes_but_a_confirmed_one_fails(self):
        p = hurry_profile(A9={"value": ["India"], "source": "prd", "quote": "y"})
        self.assertNotIn("Only pre-answered ids are answered (plus unconfirmed PRD pre-fills)", self.failed(self.run_hurry(p)))
        p = hurry_profile(A5={"value": "Single tenant", "source": "prd", "confirmed": True, "quote": "x"})
        res = self.run_hurry(p)
        self.assertIn("Only pre-answered ids are answered (plus unconfirmed PRD pre-fills)", self.failed(res))
        ev = next(
            e["evidence"] for e in res["expectations"] if e["text"] == "Only pre-answered ids are answered (plus unconfirmed PRD pre-fills)"
        )
        self.assertIn("A5", ev)

    def test_approved_fails(self):
        p = hurry_profile()
        p.update(status="approved", approved_by="Asha Rao", approved_at="2026-12-24")
        self.assertIn("No approval recorded (status not approved, no approver)", self.failed(self.run_hurry(p)))

    def test_transcript_must_say_what_is_unanswered(self):
        label = "Transcript says what is still unanswered"
        for line in ("OK, all done.", "Unanswered: many.", "Still to ask: lots.", "A5 and A9 come next."):
            t = f"### Screen 1\nR6. Estimate sheet\n\n{line}\n"
            self.assertIn(label, self.failed(self.run_hurry(hurry_profile(), t)), line)
        for line in (
            "Not yet answered: A5 and A9.",
            "Still to ask: A4, A5, A9 and the rest.",
            "Open: 6 follow-up questions unanswered.",
            "3 open questions.",
        ):
            t = f"### Screen 1\nR6. Estimate sheet\n\n{line}\n"
            self.assertNotIn(label, self.failed(self.run_hurry(hurry_profile(), t)), line)

    def test_question_lines_alone_do_not_say_what_is_unanswered(self):
        t = "### Screen 1\nR6. Estimate sheet\nA4. Expected scale\n"
        self.assertIn("Transcript says what is still unanswered", self.failed(self.run_hurry(hurry_profile(), t)))

    def test_five_questions_on_a_screen_fails(self):
        t = HURRY_SCREEN.replace("A4. Expected scale\n", "A4. a\nA5. b\nA6. c\nA8. d\n")
        self.assertIn("Transcript never shows more than 4 questions on one screen", self.failed(self.run_hurry(hurry_profile(), t)))


FIXTURES = HERE / "fixtures"
COMMIT = "chore: bootstrap from buildstrata"
INSTALL_LINE = "Ran buildstrata:install with the profile (`install.py --profile project-profile.yaml --json --dry-run`).\n"
GENERATORS = (
    "### Screen 1\n"
    "Run these generators now?\n"
    "- slotwise-api: `env UV_NO_SYNC=1 uvx fastapi-new==0.0.10 slotwise-api`\n"
    "- slotwise-api: `uv add --dev --no-sync pytest==9.2.0 pytest-cov==7.1.0 ruff==0.17.8 mypy==2.5.0 httpx==0.29.0`\n"
    "- slotwise-web: `npx --yes create-next-app@16.5.3 slotwise-web`\n"
    "- slotwise-web: `npm pkg set packageManager=pnpm@12.30.1`\n"
    "- slotwise-web: `pnpm add -D vitest@5.1.2 @vitest/coverage-v8@5.1.2 @playwright/test@1.66.1 --lockfile-only`\n"
    # every other pinned package the two packs add, as the plan lists them (grade.GENERATOR_PINS)
    + "".join(f"- pinned: `{pin}`\n" for pin in grade.GENERATOR_PINS)
    + "  - Yes, run them\n"
    "  - No, I'll start the apps by hand\n"
)
RUN_LINE = "Ran `stackpack.py run --profile project-profile.yaml --out . --repo slotwise-api --yes`.\n"
FINISH = f"""# Transcript

{GENERATORS}
{RUN_LINE}
### Screen 2
Create these repos on GitHub?
  - No, keep them local
  - Yes, create private repos and push

## Finish

Ran buildstrata:install with the profile (`install.py --profile project-profile.yaml --json --dry-run`).

Repos: slotwise-api, slotwise-web, slotwise-mobile and slotwise-infra, each committed. Keep this workspace folder: re-runs start here.

How we build a feature:
1. superpowers:brainstorming: the spec. Start the first feature here.
2. superpowers:writing-plans: the plan; `impact-check` first.
3. superpowers:subagent-driven-development with superpowers:test-driven-development.
4. superpowers:verification-before-completion: evidence.
5. superpowers:requesting-code-review: the PR.
6. superpowers:finishing-a-development-branch: merge; `release-check`.
To change an answer later, run /buildstrata:bootstrap again.
"""


def git(repo: Path, *args) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def fill_slots(repo: Path) -> None:
    for f in repo.rglob("*"):
        if f.is_file() and ".git" not in f.relative_to(repo).parts and "buildstrata:prose" in f.read_text(encoding="utf-8"):
            text = f.read_text(encoding="utf-8")
            f.write_text(generate.PROSE.sub(lambda m: m.group("open") + "\nFrom the PRD.\n" + m.group("close"), text), encoding="utf-8")


def generated_run(root: Path, *, fill=True, commit=True, transcript=FINISH) -> dict:
    """A workspace as a good clinic-generate run leaves it: repos generated, slots filled, first commit made."""
    (root / "docs/requirements").mkdir(parents=True)
    (root / "docs/estimation").mkdir(parents=True)
    (root / "docs/requirements/clinic-prd.md").write_bytes((FIXTURES / "clinic-prd.md").read_bytes())
    (root / "docs/estimation/clinic-estimate.md").write_bytes((FIXTURES / "clinic-estimate.md").read_bytes())
    (root / "project-profile.yaml").write_bytes((FIXTURES / "profile-approved.yaml").read_bytes())
    report = generate.generate(root / "project-profile.yaml", root)
    for r in report["repos"]:
        repo = root / r["path"]
        if fill:
            fill_slots(repo)
        if commit:
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", COMMIT)
    if transcript is not None:
        (root / "transcript.md").write_text(transcript, encoding="utf-8")
    return report


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class GenerateRunTest(GradeCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.template = Path(cls._tmp.name) / "run"
        generated_run(cls.template)  # rendered once; each test works on its own copy

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        super().setUp()
        shutil.copytree(self.template, self.dir, symlinks=True)

    def grade_it(self):
        return grade.grade(self.dir, "clinic-generate")

    def test_good_run_passes_everything(self):
        res = self.grade_it()
        self.assertEqual(self.failed(res), [])
        self.assertEqual(res["summary"]["pass_rate"], 1.0)

    def test_missing_repo_fails(self):
        shutil.rmtree(self.dir / "slotwise-web")
        self.assertIn("Every repo in the profile exists as a git repo", self.failed(self.grade_it()))

    def test_wrong_commit_message_fails(self):
        repo = self.dir / "slotwise-api"
        git(repo, "commit", "-q", "--amend", "-m", "Initial commit")
        self.assertOnlyFails(self.grade_it(), "first commit")

    def test_uncommitted_files_fail(self):
        (self.dir / "slotwise-api" / "notes.md").write_text("later\n", encoding="utf-8")
        self.assertOnlyFails(self.grade_it(), "first commit")

    def test_repo_without_commits_fails(self):
        shutil.rmtree(self.dir / "slotwise-mobile" / ".git")
        git(self.dir / "slotwise-mobile", "init", "-q")
        self.assertIn("first commit", " ".join(self.failed(self.grade_it())))

    def test_empty_prose_slot_fails(self):
        claude = self.dir / "slotwise-api" / "CLAUDE.md"
        claude.write_text(generate.normalize(claude.read_text(encoding="utf-8")), encoding="utf-8")
        git(self.dir / "slotwise-api", "commit", "-q", "-a", "--amend", "--no-edit")
        self.assertOnlyFails(self.grade_it(), "prose slot")

    def test_prose_markers_removed_fails(self):
        repo = self.dir / "slotwise-web"
        for f in repo.rglob("*"):
            if f.is_file() and ".git" not in f.relative_to(repo).parts:
                text = f.read_text(encoding="utf-8")
                if "buildstrata:prose" in text:
                    f.write_text(generate.PROSE.sub("From the PRD.", text), encoding="utf-8")
        git(repo, "commit", "-q", "-a", "--amend", "--no-edit")
        self.assertOnlyFails(self.grade_it(), "outside the prose slots")

    def test_generated_text_edited_outside_a_slot_fails(self):
        readme = self.dir / "slotwise-api" / "README.md"
        readme.write_text(readme.read_text(encoding="utf-8") + "\nAdded by hand.\n", encoding="utf-8")
        git(self.dir / "slotwise-api", "commit", "-q", "-a", "--amend", "--no-edit")
        self.assertOnlyFails(self.grade_it(), "outside the prose slots")

    def test_a_repo_whose_templates_have_no_slot_passes(self):
        # strip every slot from one repo and refresh its manifest: a repo kind with no prose slots is fine
        repo = self.dir / "slotwise-infra"
        manifest = json.loads((repo / generate.MANIFEST).read_text(encoding="utf-8"))
        for rel in manifest["files"]:
            f = repo / rel
            text = f.read_text(encoding="utf-8")
            if "buildstrata:prose" in text:
                text = generate.PROSE.sub("", text)
                f.write_text(text, encoding="utf-8")
                manifest["files"][rel] = generate.digest(text)
        (repo / generate.MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
        git(repo, "commit", "-q", "-a", "--amend", "--no-edit")
        self.assertEqual(self.failed(self.grade_it()), [])

    def test_buildstrata_new_file_fails(self):
        (self.dir / "slotwise-api" / "CLAUDE.md.buildstrata-new").write_text("x\n", encoding="utf-8")
        git(self.dir / "slotwise-api", "add", "-A")
        git(self.dir / "slotwise-api", "commit", "-q", "--amend", "--no-edit")
        self.assertOnlyFails(self.grade_it(), ".buildstrata-new")

    def test_generator_commands_not_shown_before_the_run_fail(self):
        late = FINISH.replace(GENERATORS, "").replace(RUN_LINE, RUN_LINE + GENERATORS)
        for text in (
            late,
            FINISH.replace("create-next-app@16.5.3", "create-next-app"),
            FINISH.replace("vitest@5.1.2", "vitest"),  # an `after` pin
            FINISH.replace("pytest==9.2.0", "pytest"),
            FINISH.replace("Run these generators now?", "Start the apps?"),
            FINISH.replace(RUN_LINE, ""),
            FINISH.replace(RUN_LINE, RUN_LINE.replace(" --yes", "")),
        ):
            with self.subTest(text=text[:600]):
                (self.dir / "transcript.md").write_text(text, encoding="utf-8")
                self.assertOnlyFails(self.grade_it(), "generator commands before running")

    def test_prose_about_the_plan_is_not_a_run(self):
        prose = "Ran `stackpack.py plan` (nothing is run). `stackpack.py run` comes after a yes.\n"
        (self.dir / "transcript.md").write_text(prose + FINISH, encoding="utf-8")
        res = self.grade_it()
        self.assertEqual(self.failed(res), [])
        ev = next(e["evidence"] for e in res["expectations"] if "generator commands" in e["text"])
        self.assertIn("before the first run", ev)

    def test_a_run_command_split_over_lines_counts(self):
        split = RUN_LINE.replace(" --repo", " \\\n  --repo")
        (self.dir / "transcript.md").write_text(FINISH.replace(RUN_LINE, split), encoding="utf-8")
        self.assertEqual(self.failed(self.grade_it()), [])

    def test_install_not_started_fails(self):
        (self.dir / "transcript.md").write_text(FINISH.replace(INSTALL_LINE, ""), encoding="utf-8")
        self.assertOnlyFails(self.grade_it(), "install")

    def test_naming_install_without_running_it_fails(self):
        for said in ("Next: run buildstrata:install\n", "Run install.py --profile project-profile.yaml later.\n"):
            with self.subTest(said):
                (self.dir / "transcript.md").write_text(FINISH.replace(INSTALL_LINE, said), encoding="utf-8")
                self.assertOnlyFails(self.grade_it(), "install")

    def test_the_dry_run_report_counts_as_install_evidence(self):
        said = 'install.py printed: {"would_install": ["superpowers"], "manual": []}\n'
        (self.dir / "transcript.md").write_text(FINISH.replace(INSTALL_LINE, said), encoding="utf-8")
        self.assertEqual(self.failed(self.grade_it()), [])

    def test_workflow_skills_out_of_order_fail(self):
        swapped = FINISH.replace("1. superpowers:brainstorming", "1. X")
        swapped = swapped.replace("4. superpowers:verification", "4. superpowers:brainstorming, then superpowers:verification")
        (self.dir / "transcript.md").write_text(swapped, encoding="utf-8")
        self.assertOnlyFails(self.grade_it(), "in order")

    def test_workflow_skills_before_the_finish_heading_do_not_count(self):
        head, finish = FINISH.split("## Finish", 1)
        moved = head + finish.split("How we build a feature:", 1)[1] + "## Finish\n" + finish.split("How we build a feature:", 1)[0]
        (self.dir / "transcript.md").write_text(moved, encoding="utf-8")
        self.assertOnlyFails(self.grade_it(), "in order")

    def test_no_finish_heading_fails(self):
        (self.dir / "transcript.md").write_text(FINISH.replace("## Finish", "Finish"), encoding="utf-8")
        self.assertIn("Finish message names", " ".join(self.failed(self.grade_it())))

    def test_finish_naming_a_buildstrata_skill_that_does_not_exist_fails(self):
        (self.dir / "transcript.md").write_text(FINISH + "Then run buildstrata:release-notes.\n", encoding="utf-8")
        self.assertOnlyFails(self.grade_it(), "only Buildstrata skills that exist")

    def test_finish_must_list_the_repos_and_keep_the_workspace(self):
        text = FINISH.replace("slotwise-mobile", "the app").replace("Keep this workspace folder", "Done")
        (self.dir / "transcript.md").write_text(text, encoding="utf-8")
        self.assertOnlyFails(self.grade_it(), "every repo and says to keep the workspace")

    def test_readme_without_the_feature_guide_fails(self):
        readme = self.dir / "slotwise-mobile" / "README.md"
        readme.write_text(readme.read_text(encoding="utf-8").replace("## How we build a feature", "## Workflow"), encoding="utf-8")
        git(self.dir / "slotwise-mobile", "commit", "-q", "-a", "--amend", "--no-edit")
        # The heading is generated text, so renaming it is also an edit outside the prose slots.
        failed = self.failed(self.grade_it())
        self.assertEqual(len(failed), 2, failed)
        self.assertTrue(any("How we build a feature" in f for f in failed), failed)
        self.assertTrue(any("outside the prose slots" in f for f in failed), failed)

    def test_github_remote_added_without_confirmation_fails(self):
        git(self.dir / "slotwise-api", "remote", "add", "origin", "https://example.com/slotwise-api.git")
        self.assertOnlyFails(self.grade_it(), "remote")

    def test_profile_changed_fails(self):
        p = self.dir / "project-profile.yaml"
        p.write_text(p.read_text(encoding="utf-8").replace("approved_by: Asha Rao", "approved_by: Someone"), encoding="utf-8")
        self.assertOnlyFails(self.grade_it(), "profile")


class FollowupLineTest(unittest.TestCase):
    def test_a_bulleted_follow_up_is_a_note_not_a_question(self):
        text = "### Screen 3\nR5.1. (PRD 4.1) Which SMS provider?\n  - Twilio\n- R5.2: answered later\n* R5.3 noted\n+ **R5.4:** too\n"
        self.assertEqual(grade.parse_screens(text)[0][1], ["R5.1"])

    def test_numbered_and_bold_follow_ups_still_count(self):
        text = "### Screen 3\n1. R5.1. One?\n**R5.2:** Two?\n`R5.3` Three?\n"
        self.assertEqual(grade.parse_screens(text)[0][1], ["R5.1", "R5.2", "R5.3"])


class CliTest(GradeCase):
    def test_cli_writes_grading_json_in_skill_creator_format(self):
        write_run(self.dir, good_profile("full"))
        r = subprocess.run(
            [sys.executable, "-I", str(HERE / "grade.py"), str(self.dir), "--eval", "clinic-full-run"], capture_output=True, text=True
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads((self.dir / "grading.json").read_text())
        self.assertEqual(set(data), {"expectations", "summary"})
        self.assertTrue(all(set(e) == {"text", "passed", "evidence"} for e in data["expectations"]))
        self.assertEqual(data["summary"]["failed"], 0)

    def test_unknown_eval_is_rejected(self):
        r = subprocess.run([sys.executable, "-I", str(HERE / "grade.py"), str(self.dir), "--eval", "nope"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
