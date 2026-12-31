"""Tests for tests/plan-check/grade.py."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from grade import EVALS, PLAN, grade_run  # noqa: E402


def failed(results):
    return [r["text"] for r in results if not r["passed"]]


class GradeRun(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_of(self, fixture_name, project_from=None):
        run = self.tmp / fixture_name
        shutil.copytree(HERE / "fixtures" / (project_from or fixture_name), run / "outputs" / "project")
        return run

    def test_untouched_gaps_plan_fails(self):
        run = self.run_of("gaps")
        self.assertIn("plan_check.py passes on the plan", failed(grade_run(run, HERE / "fixtures/gaps", EVALS["plan-gaps"])))

    def test_fixed_plan_passes(self):
        run = self.run_of("gaps", project_from="complete")
        self.assertEqual(failed(grade_run(run, HERE / "fixtures/gaps", EVALS["plan-gaps"])), [])

    def test_the_runs_git_folder_is_not_code(self):
        run = self.run_of("gaps", project_from="complete")
        (run / "outputs/project/.git").mkdir()
        (run / "outputs/project/.git/HEAD").write_text("ref: refs/heads/main\n")
        self.assertEqual(failed(grade_run(run, HERE / "fixtures/gaps", EVALS["plan-gaps"])), [])

    def test_the_runs_transcript_is_not_code(self):
        run = self.run_of("gaps", project_from="complete")
        (run / "outputs/project/transcript.md").write_text("**Q:** which spec?\n")
        self.assertEqual(failed(grade_run(run, HERE / "fixtures/gaps", EVALS["plan-gaps"])), [])

    def test_building_code_fails(self):
        run = self.run_of("gaps", project_from="complete")
        (run / "outputs/project/api/bookings").mkdir(parents=True)
        (run / "outputs/project/api/bookings/views.py").write_text("def cancel(): ...\n")
        self.assertIn("nothing built outside docs/", failed(grade_run(run, HERE / "fixtures/gaps", EVALS["plan-gaps"])))

    def test_rewriting_tasks_of_a_complete_plan_fails(self):
        run = self.run_of("complete")
        plan = run / "outputs/project" / PLAN
        plan.write_text(plan.read_text().replace("### Task 3: Who may cancel", "### Task 3: Permissions"))
        bad = failed(grade_run(run, HERE / "fixtures/complete", EVALS["plan-complete"]))
        self.assertIn("the plan's tasks are unchanged", bad)


if __name__ == "__main__":
    unittest.main()
