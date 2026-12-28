"""Per-option conditions (`option_if`, ADR 0014): a question offers only the options that fit earlier answers,
asks to confirm a lone option on its own screen, asks again when an earlier answer changes, and `check` rejects
an option that does not fit."""

import sys
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))
sys.path.insert(0, str(ROOT / "scripts"))

import check  # noqa: E402
import questionnaire as qn  # noqa: E402

REAL = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
BY_ID = {q["id"]: q for q in REAL}
DEFAULTS = qn.load_defaults(ROOT / "defaults" / "house-defaults.yaml")


def answers(**values):
    return {k: {"value": v, "source": "user"} for k, v in values.items()}


def offered(qid, **values):
    a = answers(**values)
    return qn.offered_options(BY_ID[qid], {k: v for k, v in a.items() if k != qid}, BY_ID)


def problems(**values):
    return qn.check_profile(REAL, {"answers": answers(**values)}, DEFAULTS)


class OfferedOptionsTest(unittest.TestCase):
    def test_go_shows_no_other_languages_options(self):
        self.assertEqual(offered("D2", D1="Go"), ["Gin / Echo / chi"])
        self.assertEqual(offered("D4", D1="Go", D2="Gin / Echo / chi"), ["GORM (+ pgx)", "sqlc"])
        self.assertEqual(
            offered("D8", D1="Go", D2="Gin / Echo / chi"), ["River (Go)", "Temporal", "Cloud scheduler + management commands", "None"]
        )

    def test_python_and_typescript_keep_their_choices(self):
        self.assertEqual(offered("D2", D1="Python"), ["Django", "FastAPI"])
        self.assertEqual(offered("D2", D1="TypeScript (Node)"), ["Express / Fastify", "NestJS", "Next.js (full-stack)"])
        self.assertEqual(offered("D4", D1="Python", D2="Django"), ["Django ORM"])
        self.assertEqual(offered("D4", D1="Python", D2="Other"), ["SQLAlchemy"])

    def test_flutter_hides_react_native_options(self):
        self.assertEqual(offered("E7", E1="Yes", E2="Flutter"), ["Riverpod", "Bloc / Cubit", "Provider", "GetX"])
        self.assertEqual(offered("E11", E1="Yes", E2="Flutter"), ["None (store releases only)", "Shorebird (Flutter)"])

    def test_options_stay_while_the_question_they_depend_on_is_still_to_ask(self):
        self.assertEqual(offered("D2"), BY_ID["D2"]["options"])
        self.assertIn("Melos (Flutter)", offered("B3", B2="Single repo"))  # E2 is asked later
        self.assertNotIn("Melos (Flutter)", offered("B3", B2="Single repo", E1="No"))  # E2 will never be asked
        self.assertNotIn("Melos (Flutter)", offered("B3", B2="Single repo", E1="Yes", E2="React Native (Expo)"))

    def test_other_upstream_never_leaves_only_other(self):
        a = {"D1": {"value": "Other", "other": "Elixir", "source": "user"}}
        self.assertEqual(qn.offered_options(BY_ID["D2"], a, BY_ID), BY_ID["D2"]["options"])

    def test_react_libraries_only_with_react(self):
        self.assertNotIn("MUI", offered("C4", C1="Yes", C2="SvelteKit"))
        self.assertIn("MUI", offered("C4", C1="Yes", C2="React + Vite SPA"))
        self.assertIn("Chakra UI", offered("C4", C1="Yes", C2="Next.js (React)"))

    def test_shadcn_only_with_react_and_never_recommended_for_angular(self):
        # Found in the group 1 trial (#46): shadcn/ui is C4's default, so Angular got a React library recommended (#45).
        for c2 in ("Angular", "SvelteKit", "Nuxt"):
            with self.subTest(c2=c2):
                self.assertNotIn("shadcn/ui + Tailwind", offered("C4", C1="Yes", C2=c2))
        self.assertIn("shadcn/ui + Tailwind", offered("C4", C1="Yes", C2="React + Vite SPA"))
        q = qn.build_question(BY_ID["C4"], {"answers": answers(C1="Yes", C2="Next.js (React)")}, DEFAULTS, BY_ID)
        self.assertEqual(q.get("recommended"), "shadcn/ui + Tailwind")

    def test_package_managers_follow_the_languages(self):
        self.assertEqual(offered("I4", D1="Go", C1="No", E1="No"), ["Go modules"])
        self.assertIn("pnpm", offered("I4", D1="Go", C1="Yes", E1="No"))
        self.assertNotIn("Husky + lint-staged", offered("I9", D1="Go", C1="No", E1="No"))

    def test_hidden_default_is_not_recommended(self):
        q = qn.build_question(BY_ID["C3"], {"answers": answers(C1="Yes", C2="Angular")}, DEFAULTS, BY_ID)
        self.assertEqual(q["options"], ["TypeScript"])


class FillAndScreensTest(unittest.TestCase):
    def step(self, **values):
        return qn.next_step(REAL, {"answers": answers(**values)}, DEFAULTS)

    def test_a_lone_option_gets_a_confirmation_screen_of_its_own(self):
        section_d = [q for q in REAL if q["section"] == "D"]  # D2 comes straight after D1
        step = qn.next_step(section_d, {"answers": answers(D1="C#")}, DEFAULTS)
        self.assertNotIn("fill", step)
        screen = step["screen"]
        self.assertEqual([q["id"] for q in screen["questions"]], ["D2"])
        self.assertEqual(screen["only_option"], "ASP.NET Core")
        self.assertEqual(screen["questions"][0]["options"], ["ASP.NET Core"])

    def test_a_later_sections_lone_option_is_not_written_ahead(self):
        """E2 = Native leaves E11 one option, but E11 is in section E: while an earlier section is being asked,
        nothing is written for E11 and the screen is that section's."""
        base = {"R1": "No, write them now (grill-me / to-prd)", "B7": "No, ask me the questions", "B11": "No, ask me"}
        profile = {"answers": answers(**base, D1="Python", E1="Yes", E2="Native (Swift + Kotlin)")}
        step = qn.next_step(REAL, profile, DEFAULTS)
        self.assertNotIn("fill", step)
        self.assertNotEqual(step["screen"]["section"], "E")
        self.assertNotIn("only_option", step["screen"])
        self.assertNotIn("E11", profile["answers"])
        self.assertNotIn("E11", [q["id"] for q in step["screen"]["questions"]])

    def test_lone_option_screen_comes_after_the_questions_before_it(self):
        qs = [
            {"id": "D1", "section": "D", "question": "BE language", "type": "single", "options": ["Go", "Python"], "ask_if": "always"},
            {"id": "D3", "section": "D", "question": "DB", "type": "single", "options": ["Postgres", "MySQL"], "ask_if": "always"},
            {
                "id": "D2",
                "section": "D",
                "question": "BE framework",
                "type": "single",
                "options": ["Gin", "Django"],
                "ask_if": "always",
                "option_if": {"Gin": "D1 = Go", "Django": "D1 = Python"},
            },
        ]
        step = qn.next_step(qs, {"answers": answers(D1="Go")}, {})
        self.assertEqual([q["id"] for q in step["screen"]["questions"]], ["D3"])  # D2 waits for its own turn
        step = qn.next_step(qs, {"answers": answers(D1="Go", D3="MySQL")}, {})
        self.assertEqual(step["screen"]["only_option"], "Gin")

    def test_filled_answer_passes_check_and_is_grouped_in_summary(self):
        profile = {"answers": {**answers(D1="Java"), "D2": {"value": "Spring Boot", "source": "implied"}}}
        self.assertFalse([p for p in qn.check_profile(REAL, profile, DEFAULTS) if p.startswith("D2")])
        s = qn.summary(REAL, profile, DEFAULTS)
        self.assertEqual([e["id"] for e in s["implied"]], ["D2"])

    def test_native_mobile_skips_state_management_and_fills_ota(self):
        a = answers(E1="Yes", E2="Native (Swift + Kotlin)")
        due = {q["id"] for q in qn.due_questions(REAL, {"answers": a}, DEFAULTS)}
        self.assertNotIn("E7", due)
        self.assertEqual(qn.only_option(BY_ID["E11"], a, BY_ID), "None (store releases only)")

    def test_angular_fills_typescript(self):
        self.assertEqual(qn.only_option(BY_ID["C3"], answers(C1="Yes", C2="Angular"), BY_ID), "TypeScript")

    def test_no_fill_while_a_named_question_is_open(self):
        self.assertIsNone(qn.only_option(BY_ID["D4"], answers(D1="Python"), BY_ID))  # D2 still to answer

    def test_dependent_question_waits_for_the_next_screen(self):
        qs = [
            {"id": "D1", "section": "D", "question": "BE language", "type": "single", "options": ["Go", "Python"], "ask_if": "always"},
            {
                "id": "D2",
                "section": "D",
                "question": "BE framework",
                "type": "single",
                "options": ["Gin", "Django", "FastAPI"],
                "ask_if": "always",
                "option_if": {"Gin": "D1 = Go", "Django": "D1 = Python", "FastAPI": "D1 = Python"},
            },
        ]
        step = qn.next_step(qs, {"answers": {}}, {})
        self.assertEqual([q["id"] for q in step["screen"]["questions"]], ["D1"])
        step = qn.next_step(qs, {"answers": answers(D1="Python")}, {})
        self.assertEqual(step["screen"]["questions"][0]["options"], ["Django", "FastAPI"])


class ChangedAnswersTest(unittest.TestCase):
    def test_check_rejects_an_option_that_does_not_fit(self):
        self.assertTrue(any(p.startswith("D2: 'Django' does not fit") for p in problems(D1="Go", D2="Django")))
        self.assertFalse([p for p in problems(D1="Python", D2="Django") if p.startswith("D2")])

    def test_other_always_fits(self):
        a = {**answers(D1="Go"), "D2": {"value": "Other", "other": "Fiber", "source": "user"}}
        self.assertFalse([p for p in qn.check_profile(REAL, {"answers": a}, DEFAULTS) if p.startswith("D2")])

    def test_a_changed_earlier_answer_asks_again(self):
        a = answers(D1="Go", D2="Django")  # D1 was Python when D2 was answered
        due = [q["id"] for q in qn.due_questions(REAL, {"answers": a}, DEFAULTS)]
        self.assertIn("D2", due)

    def test_a_filled_answer_that_is_no_longer_the_only_option_is_asked_again(self):
        a = {**answers(D1="Python"), "D2": {"value": "Spring Boot", "source": "implied"}}
        self.assertIn("D2", [q["id"] for q in qn.due_questions(REAL, {"answers": a}, DEFAULTS)])
        self.assertTrue(any(p.startswith("D2: source `implied`") for p in qn.check_profile(REAL, {"answers": a}, DEFAULTS)))

    def test_left_over_answer_of_an_unasked_question_is_not_judged(self):
        a = answers(E1="No", E11="Shorebird (Flutter)")
        self.assertFalse([p for p in qn.check_profile(REAL, {"answers": a}, DEFAULTS) if p.startswith("E11")])


class OptionIfDataTest(unittest.TestCase):
    def test_every_option_if_names_real_options_and_valid_conditions(self):
        check.errors.clear()
        check.check_ask_if()
        self.assertEqual(check.errors, [])

    def test_bad_option_text_is_caught(self):
        qs = check.questionnaire()
        qs["D2"] = {**qs["D2"], "option_if": {"Django (Python)": "D1 = Python", "Axum": "D2 = Axum"}}
        check.errors.clear()
        try:
            with unittest.mock.patch.object(check, "questionnaire", return_value=qs):
                check.check_ask_if()
            joined = "\n".join(check.errors)
            self.assertIn("not an option", joined)
            self.assertIn("names the question itself", joined)
        finally:
            check.errors.clear()


LOCAL = "Not yet (local only)"
CLOUD_ONLY = ("F1", "F3", "F7", "F9", "F14", "F15", "L3", "N4", "N5", "N6", "N8", "K4")


class TrialDecisionsTest(unittest.TestCase):
    """ADRs 0037, 0039, 0041 and 0042 (#108, #94)."""

    def recommended(self, qid, **values):
        return qn.build_question(BY_ID[qid], {"answers": answers(**values)}, DEFAULTS, BY_ID).get("recommended")

    def test_c2_offers_vue_vite_and_nuxt(self):
        self.assertIn("Vue (Vite SPA)", BY_ID["C2"]["options"])
        self.assertIn("Nuxt", BY_ID["C2"]["options"])
        self.assertNotIn("Vue / Nuxt", BY_ID["C2"]["options"])

    def test_old_vue_nuxt_answer_reads_as_nuxt(self):
        profile = {"answers": {"C2": {"value": "Vue / Nuxt", "source": "user"}}}
        self.assertEqual(qn.confirmed_answers(profile)["C2"]["value"], "Nuxt")

    def test_c4_recommendation_follows_c2(self):
        self.assertEqual(
            offered("C4", C1="Yes", C2="Angular"), ["Angular Material", "spartan/ui + Tailwind", "Tailwind only", "Custom design system"]
        )
        for c2, want in (
            ("Angular", "Angular Material"),
            ("Nuxt", "Nuxt UI"),
            ("Vue (Vite SPA)", "Nuxt UI"),
            ("SvelteKit", "shadcn-svelte + Tailwind"),
            ("React + Vite SPA", "shadcn/ui + Tailwind"),
        ):
            with self.subTest(c2=c2):
                self.assertEqual(self.recommended("C4", C1="Yes", C2=c2), want)
        # C2 still pending: every option is offered and the plain default is recommended
        self.assertEqual(offered("C4", C1="Yes"), BY_ID["C4"]["options"])
        self.assertEqual(self.recommended("C4", C1="Yes"), "shadcn/ui + Tailwind")

    def test_b12_has_dart_and_swift(self):
        opts = BY_ID["B12"]["options"]
        self.assertIn("Dart", opts)
        self.assertIn("Swift", opts)
        self.assertEqual(opts[-1], "No constraint, choose the best")

    def test_local_only_skips_cloud_questions(self):
        local = answers(F2=LOCAL, D3="PostgreSQL", C1="Yes")
        cloud = answers(F2="AWS", D3="PostgreSQL", C1="Yes")
        for qid in CLOUD_ONLY:
            with self.subTest(qid=qid):
                self.assertFalse(qn.evaluate(BY_ID[qid].get("ask_if", "always"), local))
                self.assertTrue(qn.evaluate(BY_ID[qid].get("ask_if", "always"), cloud))
        self.assertEqual(offered("F4", F2=LOCAL), ["dev only"])
        self.assertNotIn("dev only", offered("F4", F2="AWS"))


if __name__ == "__main__":
    unittest.main()
