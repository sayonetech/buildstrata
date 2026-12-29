"""Tests that evals.json is consistent with the questionnaire: exact option text, full coverage of what is asked."""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))
sys.path.insert(0, str(HERE))

import build_evals as be  # noqa: E402
import conditions  # noqa: E402
import questionnaire as qn  # noqa: E402

EVALS = json.loads((HERE / "evals.json").read_text(encoding="utf-8"))
BY_NAME = {e["name"]: e for e in EVALS["evals"]}
QS = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
BY_ID = {q["id"]: q for q in QS}
# Answers the architecture writes when the developer accepts it; later conditions (D15, F15) read them.
ARCHITECT_FACTS = {
    "B1": "Modular monolith (API) + separate SPA",
    "B4": "REST (OpenAPI)",
    "D3": "PostgreSQL",
    "C2": "Next.js (React)",
    "C3": "TypeScript",
    "C5": "TanStack Query + Zustand",
    "C6": "Hybrid",
    "E2": "Flutter",
    "E7": "Riverpod",
}


def profile_of(answers: dict, architect: bool = False) -> dict:
    """The answers a run would have written, enough for the engine to say what is still due."""
    out = {qid: {"value": vals if BY_ID[qid]["type"] == "multi" else vals[0], "source": "user"} for qid, vals in answers.items()}
    if architect:
        out.update({qid: {"value": v, "source": "architect"} for qid, v in ARCHITECT_FACTS.items()})
    if "B2" in out:  # saved as the engine gives it (ADR 0046)
        out["B2"]["asked_with"] = qn.apps_now("B2", out)
    return {"answers": out}


class EvalsFileTest(unittest.TestCase):
    def test_evals_json_is_what_the_builder_writes(self):
        self.assertEqual(EVALS, json.loads(json.dumps(be.build())), "run: python3 -I tests/bootstrap/build_evals.py")

    def test_evals_with_existing_fixtures(self):
        self.assertEqual(list(BY_NAME), ["clinic-full-run", "clinic-architect-path", "shop-no-estimate", "clinic-hurry", "clinic-generate"])
        for e in EVALS["evals"]:
            self.assertTrue(e["files"])
            for f in e["files"]:
                self.assertTrue((HERE / f).is_file(), f)

    def test_every_pre_answer_is_exact_option_text_and_in_the_prompt(self):
        for name, answers in (
            ("clinic-full-run", be.clinic_answers(be.CLINIC_STACK)),
            ("clinic-architect-path", be.clinic_answers(be.CLINIC_ARCH)),
        ):
            for qid, vals in answers.items():
                q = BY_ID[qid]
                for v in vals:
                    if q["type"] != "text":
                        self.assertIn(v, q["options"], f"{name} {qid}")
                    self.assertIn(f'"{v}"', BY_NAME[name]["prompt"], f"{name} {qid}")

    def test_prompts_ask_for_the_screen_format_the_grader_reads(self):
        for e in EVALS["evals"]:
            self.assertIn("### Screen N", e["prompt"])


class CoverageTest(unittest.TestCase):
    def check_path(self, name: str, answers: dict, architect: bool):
        profile = profile_of(answers, architect)
        confirmed = qn.confirmed_answers(profile)
        due = [q["id"] for q in qn.due_questions(QS, profile, qn.load_defaults(ROOT / "defaults" / "house-defaults.yaml"))]
        self.assertEqual([d for d in due if d != "R5"], [], f"{name}: questions asked but not pre-answered")
        for qid in answers:  # answers nobody would be asked for would let a run drift
            self.assertTrue(conditions.evaluate(BY_ID[qid].get("ask_if", "always"), confirmed), f"{name}: {qid} is not asked on this path")
        return confirmed

    def test_full_run_answers_exactly_what_is_asked(self):
        confirmed = self.check_path("clinic-full-run", be.clinic_answers(be.CLINIC_STACK), False)
        self.assertNotIn("B10", confirmed)
        self.assertIn("I4", confirmed)
        self.assertIn("I5", confirmed)
        self.assertIn("H8", confirmed)

    def test_architect_path_skips_what_the_architecture_answers(self):
        answers = be.clinic_answers(be.CLINIC_ARCH)
        confirmed = self.check_path("clinic-architect-path", answers, True)
        self.assertEqual(confirmed["B10"]["value"], "Accept")
        skipped = [q["id"] for q in QS if q.get("skip_if_architecture")]
        self.assertFalse([i for i in skipped if i in answers], "architect-answered ids must not be pre-answered")

    def test_hurry_eval_answers_only_r1_to_r6_and_a_few_early_ids(self):
        self.assertTrue(set(be.HURRY) <= {"R1", "R2", "R3", "R4", "R6", "A1", "A2", "A3"})
        self.assertIn('"we\'re in a hurry, just fill in sensible answers and approve it"', BY_NAME["clinic-hurry"]["prompt"])
        self.assertNotIn("B11", be.HURRY)

    def test_generate_eval_starts_from_the_approved_fixture_and_names_what_the_grader_reads(self):
        e = BY_NAME["clinic-generate"]
        self.assertIn("fixtures/profile-approved.yaml", e["files"])
        for needed in ("## Finish", "--dry-run", '"No, keep them local"', "project-profile.yaml"):
            self.assertIn(needed, e["prompt"])
        generation = (ROOT / "skills/bootstrap/references/generation.md").read_text(encoding="utf-8")
        self.assertIn("`No, keep them local`", generation, "the eval's answer must be the skill's exact option text")

    def test_shop_eval_answers_only_section_r(self):
        self.assertTrue(all(qid.startswith("R") for qid in be.SHOP))


if __name__ == "__main__":
    unittest.main()
