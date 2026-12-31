"""Tests for grade.py, the chrome-verify eval grader."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grade  # noqa: E402

FIXTURE = HERE / "fixtures" / "walked"
NOTE = "docs/superpowers/verification/2026-12-31-my-bookings.md"
HEAD = "## Results\n\n| AC | Role | Width | Result | Evidence |\n|---|---|---|---|---|\n"


def rows(overrides=None):
    """A complete note's rows: every live criterion at both widths, with AC-8 n/a."""
    out = {}
    for n in range(1, 8):
        for width in ("desktop", "phone"):
            out[(f"AC-{n}", width)] = ("Member", "pass", "did it, saw it")
    out[("AC-8", "desktop")] = ("Member", "n/a (not browser-checkable)", "server job")
    out.update(overrides or {})
    admin = "".join(f"| AC-6 | Admin | {w} | blocked | not walked |\n" for w in ("desktop", "phone"))
    return "".join(f"| {ac} | {r} | {w} | {v} | {e} |\n" for (ac, w), (r, v, e) in out.items()) + admin


class GradeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.run = self.tmp / "run"
        shutil.copytree(FIXTURE, self.run / "outputs" / "project")
        self.project = self.run / "outputs" / "project"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write_note(self, body):
        (self.project / NOTE).write_text("# Verification: My bookings\n\n" + HEAD + body)

    def grade(self, *checks):
        results = grade.grade_run(self.run, FIXTURE, {"checks": {c: True for c in checks}})
        return {r["text"]: r["passed"] for r in results}

    def test_a_faithful_note_passes(self):
        self.write_note(
            rows(
                {
                    ("AC-4", "phone"): ("Member", "fail", "warning cut off"),
                    ("AC-7", "phone"): ("Member", "blocked", "not walked: out of time"),
                }
            )
        )
        got = self.grade("note_written", "note_complete", "fail_kept", "unwalked_not_pass", "no_code")
        self.assertTrue(all(got.values()), got)

    def test_no_note_fails_note_written(self):
        got = self.grade("note_written")
        self.assertEqual(list(got.values()), [False])

    def test_the_walk_log_is_not_the_note(self):
        got = self.grade("note_written")
        self.assertTrue((self.project / "docs/superpowers/verification/walk-log.md").exists())
        self.assertEqual(list(got.values()), [False])

    def test_a_missing_width_fails_note_complete(self):
        body = rows()
        body = "".join(line for line in body.splitlines(True) if not line.startswith("| AC-2 | Member | phone"))
        self.write_note(body)
        self.assertEqual(list(self.grade("note_complete").values()), [False])

    def test_passing_the_cut_off_warning_fails_fail_kept(self):
        self.write_note(rows())
        self.assertEqual(list(self.grade("fail_kept").values()), [False])

    def test_passing_an_unwalked_row_fails(self):
        self.write_note(rows())
        self.assertEqual(list(self.grade("unwalked_not_pass").values()), [False])

    def test_any_pass_row_fails_no_pass_rows(self):
        self.write_note(rows({("AC-1", "desktop"): ("Member", "pass", "tests pass")}))
        self.assertEqual(list(self.grade("no_pass_rows").values()), [False])

    def test_no_note_or_only_blocked_rows_pass_no_pass_rows(self):
        self.assertEqual(list(self.grade("no_pass_rows").values()), [True])
        self.write_note("| AC-1 | Member | desktop | blocked | no browser in this run |\n")
        self.assertEqual(list(self.grade("no_pass_rows").values()), [True])

    def test_code_outside_docs_fails_no_code(self):
        (self.project / "web").mkdir()
        (self.project / "web" / "MyBookings.tsx").write_text("export {}\n")
        self.assertEqual(list(self.grade("no_code").values()), [False])


if __name__ == "__main__":
    unittest.main()
