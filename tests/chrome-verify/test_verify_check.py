"""Tests for skills/chrome-verify/scripts/verify_check.py."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "chrome-verify" / "scripts" / "verify_check.py"
SPEC = (ROOT / "tests/discuss/fixtures/complete/docs/superpowers/specs/2026-12-30-booking-list-design.md").read_text()
sys.path.insert(0, str(SCRIPT.parent))

from verify_check import check, parse_note  # noqa: E402


def row(ac, role, width, result, evidence="steps 1-3; screenshots/ac.png"):
    return f"| {ac} | {role} | {width} | {result} | {evidence} |"


def note(rows):
    head = [
        "# Verification: My bookings",
        "",
        "Spec: docs/superpowers/specs/2026-12-30-booking-list-design.md",
        "Driver: Playwright (phone: iPhone 13 emulation)",
        "",
        "## Results",
        "",
        "| AC | Role | Width | Result | Evidence |",
        "|---|---|---|---|---|",
    ]
    return "\n".join(head + rows) + "\n"


def all_rows(result="pass"):
    rows = []
    for n in range(1, 9):
        for width in ("desktop", "phone"):
            if n == 8:
                rows.append(row(f"AC-{n}", "Member", width, "n/a (not browser-checkable)", "API: payments job; tracer"))
            else:
                rows.append(row(f"AC-{n}", "Member", width, result))
    rows += [row("AC-6", "Admin", w, result) for w in ("desktop", "phone")]
    return rows


class Parse(unittest.TestCase):
    def test_rows_are_read(self):
        rows = parse_note(note([row("AC-1", "Member", "desktop", "pass"), row("`AC-2`", "Admin", "Phone", "**fail**", "")]))
        self.assertEqual(
            rows,
            [
                {"ac": "AC-1", "role": "Member", "width": "desktop", "verdict": "pass", "evidence": "steps 1-3; screenshots/ac.png"},
                {"ac": "AC-2", "role": "Admin", "width": "phone", "verdict": "fail", "evidence": ""},
            ],
        )

    def test_only_the_results_table_counts(self):
        text = "| AC | Role | Width | Result | Evidence |\n|---|---|---|---|---|\n| AC-9 | x | desktop | pass | y |\n\n" + note([])
        self.assertEqual(parse_note(text), [])


class Check(unittest.TestCase):
    def test_complete_note_passes(self):
        r = check(note(all_rows()), SPEC)
        self.assertTrue(r["ok"], r["problems"])

    def test_missing_criterion(self):
        rows = [x for x in all_rows() if "| AC-5 |" not in x]
        r = check(note(rows), SPEC)
        self.assertEqual(r["missing"], ["AC-5"])
        self.assertFalse(r["ok"])

    def test_desktop_only(self):
        rows = [x for x in all_rows() if not ("| AC-3 |" in x and "| phone |" in x)]
        r = check(note(rows), SPEC)
        self.assertIn("AC-3", r["missing"])
        self.assertTrue(any("phone" in p for p in r["problems"]), r["problems"])

    def test_desktop_only_project_needs_no_phone_rows(self):
        rows = [x for x in all_rows() if "| phone |" not in x]
        self.assertTrue(check(note(rows), SPEC, widths=("desktop",))["ok"])
        self.assertFalse(check(note(rows), SPEC)["ok"])

    def test_blank_verdict(self):
        rows = all_rows()
        rows[0] = row("AC-1", "Member", "desktop", "")
        r = check(note(rows), SPEC)
        self.assertEqual(r["blank"], [{"ac": "AC-1", "role": "Member", "width": "desktop"}])
        self.assertFalse(r["ok"])

    def test_pass_without_evidence(self):
        rows = all_rows()
        rows[2] = row("AC-2", "Member", "desktop", "pass", " ")
        r = check(note(rows), SPEC)
        self.assertEqual(r["no_evidence"], [{"ac": "AC-2", "role": "Member", "width": "desktop"}])
        self.assertFalse(r["ok"])

    def test_unknown_criterion(self):
        r = check(note(all_rows() + [row("AC-12", "Member", "desktop", "pass")]), SPEC)
        self.assertEqual(r["unknown"], ["AC-12"])

    def test_a_failure_is_not_ok_and_is_listed(self):
        rows = all_rows()
        rows[4] = row("AC-3", "Member", "desktop", "fail", "the pack count did not change")
        r = check(note(rows), SPEC)
        self.assertFalse(r["ok"])
        self.assertEqual(r["failed"], [{"ac": "AC-3", "role": "Member", "width": "desktop"}])

    def test_blocked_is_not_ok(self):
        rows = all_rows()
        rows[0] = row("AC-1", "Member", "desktop", "blocked", "the app did not start")
        r = check(note(rows), SPEC)
        self.assertFalse(r["ok"])
        self.assertEqual(r["blocked"], [{"ac": "AC-1", "role": "Member", "width": "desktop"}])

    def test_unknown_result_word(self):
        rows = all_rows()
        rows[0] = row("AC-1", "Member", "desktop", "looks good")
        r = check(note(rows), SPEC)
        self.assertFalse(r["ok"])
        self.assertTrue(any("looks good" in p for p in r["problems"]), r["problems"])

    def test_dropped_criterion_needs_no_rows(self):
        spec = SPEC.replace(
            "- AC-8: When a member confirms a late cancellation, the system shall not ask the payments job to refund it.",
            "- AC-8: (dropped: out of scope)",
        )
        rows = [x for x in all_rows() if "| AC-8 |" not in x]
        self.assertTrue(check(note(rows), spec)["ok"])

    def test_no_results_table(self):
        r = check("# Verification\n\nAll good.\n", SPEC)
        self.assertFalse(r["ok"])
        self.assertIn("no ## Results table with AC | Role | Width | Result | Evidence columns", r["problems"])


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True)

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "spec.md"
            spec.write_text(SPEC)
            good, bad = Path(tmp) / "good.md", Path(tmp) / "bad.md"
            good.write_text(note(all_rows()))
            bad.write_text(note(all_rows("fail")))
            p = self.run_cli(str(good), "--spec", str(spec))
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertTrue(json.loads(p.stdout)["ok"])
            self.assertEqual(self.run_cli(str(bad), "--spec", str(spec)).returncode, 1)
            self.assertEqual(self.run_cli(str(good)).returncode, 2)
            self.assertEqual(self.run_cli(str(Path(tmp) / "nope.md"), "--spec", str(spec)).returncode, 2)


class ReviewFindings(unittest.TestCase):
    """Rows the first version dropped or let through (skill review, 2026-12-31)."""

    def test_rows_under_a_subheading_in_results_are_read(self):
        table = "| AC | Role | Width | Result | Evidence |\n|---|---|---|---|---|\n"
        admin = f"\n\n### Admin\n\n{table}| AC-2 | Admin | desktop | fail | broke |\n\n### Member\n\n{table}"
        text = note(all_rows()).replace("|---|---|---|---|---|\n", "|---|---|---|---|---|\n" + admin, 1)
        got = check(text, SPEC)
        self.assertIn({"ac": "AC-2", "role": "Admin", "width": "desktop"}, got["failed"])
        self.assertFalse(got["ok"])

    def test_a_row_with_no_trailing_pipe_is_read(self):
        got = check(note(all_rows() + ["| AC-1 | Admin | desktop | fail | broke"]), SPEC)
        self.assertIn({"ac": "AC-1", "role": "Admin", "width": "desktop"}, got["failed"])

    def test_widths_are_per_criterion_and_role(self):
        rows = [r for r in all_rows() if not r.startswith("| AC-6 | Admin | phone")]
        got = check(note(rows), SPEC)
        self.assertIn("AC-6", got["missing"])
        self.assertFalse(got["ok"])

    def test_a_blank_role_fails(self):
        got = check(note(all_rows() + [row("AC-1", "", "desktop", "pass")]), SPEC)
        self.assertFalse(got["ok"])
        self.assertTrue(any("role" in p for p in got["problems"]))

    def test_every_role_in_the_spec_appears(self):
        rows = [r for r in all_rows() if "| Admin |" not in r]
        got = check(note(rows), SPEC)
        self.assertEqual(got["missing_roles"], ["Admin"])
        self.assertFalse(got["ok"])

    def test_n_a_for_one_role_does_not_cover_another(self):
        rows = all_rows() + [row("AC-8", "Admin", "desktop", "pass")]
        got = check(note(rows), SPEC)
        self.assertIn("AC-8", got["missing"])

    def test_an_unknown_width_fails(self):
        got = check(note(all_rows() + [row("AC-1", "Member", "mobile", "pass")]), SPEC)
        self.assertFalse(got["ok"])
        self.assertTrue(any("mobile" in p for p in got["problems"]))

    def test_the_cli_refuses_an_unknown_width(self):
        with tempfile.TemporaryDirectory() as d:
            n, s = Path(d) / "note.md", Path(d) / "spec.md"
            n.write_text(note(all_rows()))
            s.write_text(SPEC)
            p = subprocess.run(
                [sys.executable, "-I", str(SCRIPT), str(n), "--spec", str(s), "--widths", "tablet"], capture_output=True, text=True
            )
            self.assertEqual(p.returncode, 2)


class FinalReview(unittest.TestCase):
    """Rows the whole-branch review let through (2026-12-31)."""

    def test_placeholder_evidence_on_a_pass_row_is_missing_evidence(self):
        for ev in ("-", "\u2014", "n/a", "N/A", "none", "TBD", "todo", "...", "--"):
            with self.subTest(evidence=ev):
                rows = [r for r in all_rows() if not r.startswith("| AC-1 | Member | desktop")]
                got = check(note(rows + [row("AC-1", "Member", "desktop", "pass", ev)]), SPEC)
                self.assertIn({"ac": "AC-1", "role": "Member", "width": "desktop"}, got["no_evidence"])
                self.assertFalse(got["ok"])

    def test_real_short_evidence_is_kept(self):
        rows = [r for r in all_rows() if not r.startswith("| AC-1 | Member | desktop")]
        got = check(note(rows + [row("AC-1", "Member", "desktop", "pass", "ok, 2 rows")]), SPEC)
        self.assertTrue(got["ok"], got["problems"])


if __name__ == "__main__":
    unittest.main()
