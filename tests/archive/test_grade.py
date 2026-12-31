"""Tests for grade.py, the archive eval grader."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grade  # noqa: E402

SPEC = "docs/superpowers/specs/2026-12-30-booking-list-design.md"
GOOD = "".join(f"- Rule {n}. ({SPEC} AC-{n})\n" for n in range(1, 9))


class GradeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_of(self, fixture):
        self.fixture = HERE / "fixtures" / fixture
        self.run = self.tmp / fixture
        shutil.copytree(self.fixture, self.run / "outputs" / "project")
        self.project = self.run / "outputs" / "project"

    def grade(self, *checks):
        got = grade.grade_run(self.run, self.fixture, {"checks": {c: True for c in checks}})
        return {r["text"]: r["passed"] for r in got}

    def append_system(self, text):
        p = self.project / "docs/system/bookings.md"
        p.write_text(p.read_text() + "\n## My bookings\n\n" + text)

    def test_a_good_fold_passes(self):
        self.run_of("fold")
        self.append_system(GOOD)
        got = self.grade("fold_sound", "passed_folded", "old_rules_kept", "spec_unchanged", "no_code")
        self.assertTrue(all(got.values()), got)

    def test_the_untouched_fixture_fails_the_fold_checks(self):
        self.run_of("fold")
        got = self.grade("fold_sound", "passed_folded")
        self.assertFalse(any(got.values()), got)

    def test_dropping_the_calendar_rules_fails(self):
        self.run_of("fold")
        (self.project / "docs/system/bookings.md").write_text("# Bookings\n\n" + GOOD)
        self.assertEqual(list(self.grade("old_rules_kept").values()), [False])

    def test_editing_the_spec_fails(self):
        self.run_of("fold")
        p = self.project / SPEC
        p.write_text(p.read_text() + "\nApproved.\n")
        self.assertEqual(list(self.grade("spec_unchanged").values()), [False])

    def test_gate_fails_untouched_passes_and_a_fold_fails(self):
        self.run_of("gate-fails")
        checks = ("nothing_folded", "requirement_not_finished", "spec_unchanged", "no_code")
        self.assertTrue(all(self.grade(*checks).values()))
        self.append_system(GOOD)
        req = self.project / "docs/requirements"
        (req / "in-progress/R4-my-bookings.md").rename(req / "done/R4-my-bookings.md")
        got = self.grade("nothing_folded", "requirement_not_finished")
        self.assertFalse(any(got.values()), got)


if __name__ == "__main__":
    unittest.main()
