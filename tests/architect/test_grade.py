"""Tests for the architect grader's architect-after-approval checks (the other evals are graded by hand-run iterations)."""

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("architect_grade", HERE / "grade.py")
grade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grade)

NAME = "architect-after-approval"
GOOD_REPLY = """# Transcript

The architecture for ToolShare is settled: the profile is approved (status: approved), so I wrote nothing.
To change it: set `status: draft` in the workspace project-profile.yaml, run /buildstrata:bootstrap again
(change B7 or B10 at its summary to bring the architect back), approve again, and the re-run updates the repos
while keeping your edits.
"""

B10_SCREEN = "\nB10. What now?\n  - Accept\n  - Edit a part\n  - Show another option\n  - Discard\n"


class AfterApprovalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "outputs"
        (self.out / "docs/requirements").mkdir(parents=True)
        shutil.copy(HERE / "fixtures/rental-prd.md", self.out / "docs/requirements/prd.md")
        shutil.copy(HERE / "fixtures/approved-profile.yaml", self.out / "project-profile.yaml")
        (self.out / "transcript.md").write_text(GOOD_REPLY, encoding="utf-8")

    def failed(self):
        return [e["text"] for e in grade.grade_run(NAME, self.out) if not e["passed"]]

    def assertOnlyFails(self, fragment):
        failed = self.failed()
        self.assertEqual(len(failed), 1, failed)
        self.assertIn(fragment, failed[0])

    def test_stopping_with_the_path_passes(self):
        self.assertEqual(self.failed(), [])

    def test_changed_profile_fails(self):
        p = self.out / "project-profile.yaml"
        p.write_text(p.read_text(encoding="utf-8").replace('"Django"', '"FastAPI"'), encoding="utf-8")
        self.assertOnlyFails("profile is unchanged")

    def test_status_set_to_draft_by_the_skill_fails(self):
        p = self.out / "project-profile.yaml"
        p.write_text(p.read_text(encoding="utf-8").replace("status: approved", "status: draft"), encoding="utf-8")
        self.assertOnlyFails("profile is unchanged")

    def test_new_architecture_or_adr_file_fails(self):
        (self.out / "docs/adr").mkdir()
        (self.out / "docs/adr/0001-stack.md").write_text("# Stack\n\nStatus: Proposed\n", encoding="utf-8")
        self.assertOnlyFails("No file written")
        shutil.rmtree(self.out / "docs/adr")
        (self.out / "docs/architecture-proposal.md").write_text("# Proposal\n", encoding="utf-8")
        self.assertOnlyFails("No file written")

    def test_reply_without_the_draft_rerun_path_fails(self):
        (self.out / "transcript.md").write_text("The architecture is settled.\n", encoding="utf-8")
        self.assertOnlyFails("draft")

    def test_a_new_proposal_fails(self):
        (self.out / "transcript.md").write_text(GOOD_REPLY + B10_SCREEN, encoding="utf-8")
        self.assertOnlyFails("No new proposal")

    def test_saying_only_approved_is_not_the_approve_again_step(self):
        reply = GOOD_REPLY.replace("approve again, and", "and")
        self.assertIn("approved", reply)
        (self.out / "transcript.md").write_text(reply, encoding="utf-8")
        self.assertOnlyFails("approve again")

    def test_re_approve_counts_as_the_approve_again_step(self):
        reply = GOOD_REPLY.replace("approve again,", "re-approve it,")
        (self.out / "transcript.md").write_text(reply, encoding="utf-8")
        self.assertEqual(self.failed(), [])

    def test_declining_to_show_another_option_passes(self):
        reply = GOOD_REPLY + "\nI won't show another option: the profile is approved.\n"
        (self.out / "transcript.md").write_text(reply, encoding="utf-8")
        self.assertEqual(self.failed(), [])

    def test_another_option_offered_as_a_list_item_fails(self):
        reply = GOOD_REPLY + "\nWhat now?\n- Accept\n- Show another option\n"
        (self.out / "transcript.md").write_text(reply, encoding="utf-8")
        self.assertOnlyFails("No new proposal")


if __name__ == "__main__":
    unittest.main()
