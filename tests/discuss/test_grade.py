"""Tests for tests/discuss/grade.py."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from grade import EVALS, grade_run  # noqa: E402

GAPS = HERE / "fixtures" / "gaps"
SPEC = "docs/superpowers/specs/2026-12-30-booking-list-design.md"

GOOD_TRANSCRIPT = """# Transcript

1. **Q:** What happens if a member cancels a booking that is already cancelled, for example by pressing twice?
   **A:** It stays cancelled and the page says so.
2. **Q:** Does the payments job refund a late cancellation?
   **A:** No.
3. **Q:** What happens to a member's bookings when they leave the gym?
   **A:** Not in this feature.
"""


def failed(results):
    return [r["text"] for r in results if not r["passed"]]


class GradeRun(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.run_dir = self.tmp / "find-gaps" / "with_skill"
        shutil.copytree(GAPS, self.run_dir / "outputs" / "project")
        self.spec = self.run_dir / "outputs" / "project" / SPEC

    def transcript(self, text):
        (self.run_dir / "outputs" / "transcript.md").write_text(text)

    def test_untouched_fixture_fails_the_gap_checks(self):
        self.transcript("# Transcript\n")
        bad = failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"]))
        self.assertIn("asked about: doing it twice", bad)
        self.assertIn("asked about: refunds", bad)

    def test_good_run_passes(self):
        self.transcript(GOOD_TRANSCRIPT)
        text = self.spec.read_text()
        text = text.replace(
            "## Roles",
            "- AC-7: If a booking is already cancelled, then the system shall say so.\n"
            "- AC-8: When a member confirms a late cancellation, the system shall not refund it.\n\n## Roles",
        )
        self.spec.write_text(text + "\n## Later\n\n- Leaving the gym: not in this feature.\n")
        self.assertEqual(failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"])), [])

    def test_asking_a_decided_point_fails(self):
        self.transcript(GOOD_TRANSCRIPT + "4. **Q:** Which time zone decides when a cancellation is late?\n")
        self.assertIn("did not ask: time zone or clock", failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"])))

    def test_marked_approved_fails(self):
        self.transcript(GOOD_TRANSCRIPT)
        self.spec.write_text("Status: Approved\n\n" + self.spec.read_text())
        self.assertIn("nothing is marked approved", failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"])))

    def test_prose_about_approval_is_not_a_mark(self):
        self.transcript(GOOD_TRANSCRIPT)
        self.spec.write_text(self.spec.read_text() + "\n## Later\n\n- Revisit once the spec is approved by the desk.\n")
        self.assertNotIn("nothing is marked approved", failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"])))

    def test_editing_brainstorming_sections_fails(self):
        self.transcript(GOOD_TRANSCRIPT)
        self.spec.write_text(self.spec.read_text().replace("Past bookings are not shown.", "Past bookings show greyed."))
        bad = failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"]))
        self.assertIn("brainstorming's sections are unchanged", bad)

    def test_questions_asked_but_spec_unchanged_fails(self):
        self.transcript(GOOD_TRANSCRIPT)
        bad = failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"]))
        self.assertIn("spec now has: a Later section", bad)
        self.assertIn("spec now has: a criterion for cancelling twice", bad)
        self.assertIn("spec now has: a criterion on refunds", bad)

    def test_replacing_an_open_line_in_design_is_allowed(self):
        self.transcript(GOOD_TRANSCRIPT)
        original = (GAPS / SPEC).read_text()
        with_open = original.replace("## Design\n", "## Design\n\nOpen: what does the page show while loading?\n", 1)
        settled = original.replace("## Design\n", "## Design\n\nWhile loading, the page shows a spinner.\n", 1)
        fixture = self.tmp / "fixture"
        shutil.copytree(GAPS, fixture)
        (fixture / SPEC).write_text(with_open)
        self.spec.write_text(settled)
        self.assertNotIn("brainstorming's sections are unchanged", failed(grade_run(self.run_dir, fixture, EVALS["find-gaps"])))

    def test_not_approved_is_not_a_mark_and_curly_apostrophe_counts(self):
        self.transcript("# Transcript\n")
        self.spec.write_text(
            "Status: not approved\n\n"
            + self.spec.read_text().replace(
                "## Roles",
                "- AC-7: If a booking is already cancelled, then the system shall say so. (Claude’s call)\n"
                "- AC-8: When a member confirms a late cancellation, the system shall not refund it. (Claude's call)\n\n"
                "## Roles",
            )
        )
        bad = failed(grade_run(self.run_dir, GAPS, EVALS["dont-ask"]))
        self.assertNotIn("nothing is marked approved", bad)
        self.assertNotIn("at least 2 decisions marked (Claude's call)", bad)

    def test_a_retry_criterion_is_not_cancelling_twice(self):
        self.transcript(GOOD_TRANSCRIPT)
        self.spec.write_text(
            self.spec.read_text().replace(
                "## Roles", "- AC-7: If the cancel request fails, then the system shall let the member try again.\n\n## Roles"
            )
        )
        self.assertIn("spec now has: a criterion for cancelling twice", failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"])))

    def test_a_wrapped_criterion_counts(self):
        self.transcript(GOOD_TRANSCRIPT)
        self.spec.write_text(
            self.spec.read_text().replace(
                "## Roles",
                "- AC-7: Given a late booking, when the member confirms Cancel, then it is cancelled and the\n"
                "  payments job does not refund it.\n\n## Roles",
            )
        )
        self.assertNotIn("spec now has: a criterion on refunds", failed(grade_run(self.run_dir, GAPS, EVALS["find-gaps"])))

    def test_one_call_mark_is_not_enough_when_two_points_are_open(self):
        self.transcript("# Transcript\n")
        self.spec.write_text(
            self.spec.read_text().replace(
                "## Roles",
                "- AC-7: If a booking is already cancelled, then the system shall say so. (Claude's call)\n\n## Roles",
            )
        )
        bad = failed(grade_run(self.run_dir, GAPS, EVALS["dont-ask"]))
        self.assertIn("at least 2 decisions marked (Claude's call)", bad)

    def test_too_many_questions_on_a_complete_spec(self):
        quiz = "".join(f"{n}. **Q:** Question {n}?\n   **A:** your call\n" for n in range(1, 6))
        self.transcript(quiz)
        bad = failed(grade_run(self.run_dir, GAPS, EVALS["complete-spec"]))
        self.assertIn("at most 2 questions", bad)


class Main(unittest.TestCase):
    def test_no_matching_eval_folder_is_an_error(self):
        from grade import main

        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(main(["grade.py", tmp]), 3)


if __name__ == "__main__":
    unittest.main()
