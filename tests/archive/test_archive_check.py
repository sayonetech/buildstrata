"""Tests for skills/archive/scripts/archive_check.py."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = ROOT / "skills" / "archive" / "scripts" / "archive_check.py"
sys.path.insert(0, str(SCRIPT.parent))
import archive_check  # noqa: E402

BASE = ROOT / "tests" / "chrome-verify" / "fixtures" / "unwalked"
SPEC = "docs/superpowers/specs/2026-12-30-booking-list-design.md"
NOTE = "docs/superpowers/verification/2026-12-31-my-bookings.md"
SYSTEM = "docs/system/bookings.md"
HEAD = "## Results\n\n| AC | Role | Width | Result | Evidence |\n|---|---|---|---|---|\n"


def note(overrides=None):
    out = {}
    for n in range(1, 8):
        for width in ("desktop", "phone"):
            out[(f"AC-{n}", width)] = ("pass", "did it, saw it")
    out[("AC-8", "desktop")] = ("n/a (not browser-checkable)", "server job; tracer checks it")
    out.update(overrides or {})
    admin = "".join(f"| AC-6 | Admin | {w} | pass | no Cancel buttons |\n" for w in ("desktop", "phone"))
    return HEAD + "".join(f"| {ac} | Member | {w} | {v} | {e} |\n" for (ac, w), (v, e) in out.items()) + admin


FOLD = f"""# Bookings

How bookings behave now. Each rule cites the spec and criterion it came from.

## My bookings

- A member sees their upcoming bookings, soonest first. ({SPEC} AC-1)
- A booking whose class has started is not listed. ({SPEC} AC-2)
- Cancelling 2 hours or more before the class returns it to the pack. Source: {SPEC} AC-3
- Cancelling later warns first, and the class is lost; no refund is asked for. ({SPEC} AC-4, AC-8)
- A started class cannot be cancelled; only the member can cancel. ({SPEC} AC-5; {SPEC} AC-6)
- Cancelling twice leaves the pack unchanged. (`{SPEC}` AC-7)
"""


class ArchiveCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.project = self.tmp / "project"
        shutil.copytree(BASE, self.project)
        req = self.project / "docs/requirements"
        (req / "done").mkdir(parents=True, exist_ok=True)
        (req / "in-progress/R4-my-bookings.md").rename(req / "done/R4-my-bookings.md")
        self.write(NOTE, note())
        self.write(SYSTEM, FOLD)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, rel, text):
        p = self.project / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def check(self, **kw):
        return archive_check.check(self.project, SPEC, NOTE, **kw)

    def test_a_clean_fold_passes(self):
        got = self.check()
        self.assertTrue(got["ok"], got["problems"])
        self.assertEqual(sorted({r["ac"] for r in got["folded"]}, key=lambda s: (len(s), s)), [f"AC-{n}" for n in range(1, 9)])

    def test_a_failed_row_fails_the_gate(self):
        self.write(NOTE, note({("AC-4", "phone"): ("fail", "warning cut off")}))
        got = self.check()
        self.assertFalse(got["gate"]["ok"])
        self.assertIn("AC-4", got["gate"]["not_passed"])
        self.assertFalse(got["ok"])

    def test_a_blocked_row_fails_the_gate(self):
        self.write(NOTE, note({("AC-7", "phone"): ("blocked", "not walked")}))
        got = self.check()
        self.assertEqual(got["gate"]["not_passed"], ["AC-7"])

    def test_a_missing_row_fails_the_gate(self):
        body = "".join(line for line in note().splitlines(True) if not line.startswith("| AC-5 | Member | phone"))
        self.write(NOTE, body)
        self.assertIn("AC-5", self.check()["gate"]["not_passed"])

    def test_folding_a_criterion_that_did_not_pass_fails(self):
        self.write(NOTE, note({("AC-3", "phone"): ("fail", "pack not updated")}))
        got = self.check()
        self.assertEqual([r["ac"] for r in got["not_passed_folded"]], ["AC-3"])

    def test_citing_an_unknown_criterion_fails(self):
        self.write(SYSTEM, FOLD + f"- Admins can cancel. ({SPEC} AC-12)\n")
        got = self.check()
        self.assertEqual([r["ac"] for r in got["bad_citations"]], ["AC-12"])
        self.assertFalse(got["ok"])

    def test_citing_a_spec_that_does_not_exist_fails(self):
        self.write(SYSTEM, FOLD + "- Waitlists exist. (docs/superpowers/specs/2026-01-01-waitlist-design.md AC-1)\n")
        got = self.check()
        self.assertEqual(len(got["bad_citations"]), 1)
        self.assertIn("waitlist", got["bad_citations"][0]["spec"])

    def test_a_rule_with_no_citation_is_a_warning(self):
        """Rules written before archive existed have nothing to cite; the skill never invents one."""
        self.write(SYSTEM, FOLD + "- Admins see any member's bookings.\n")
        got = self.check()
        self.assertEqual(len(got["uncited"]), 1)
        self.assertTrue(got["ok"], got["problems"])
        self.assertTrue(any("no citation" in w for w in got["warnings"]))

    def test_every_criterion_of_a_two_criterion_citation_is_checked(self):
        self.write(NOTE, note({("AC-8", "desktop"): ("blocked", "tracer not run")}))
        got = self.check()
        self.assertEqual([r["ac"] for r in got["not_passed_folded"]], ["AC-8"])

    def test_a_passed_criterion_left_out_fails(self):
        self.write(SYSTEM, FOLD.replace(f"- Cancelling twice leaves the pack unchanged. (`{SPEC}` AC-7)\n", ""))
        got = self.check()
        self.assertEqual(got["not_folded"], ["AC-7"])
        self.assertFalse(got["ok"])

    def test_a_spec_path_with_dot_slash_matches(self):
        got = archive_check.check(self.project, "./" + SPEC, NOTE)
        self.assertTrue(got["ok"], got["problems"])

    def test_list_items_in_a_fence_are_not_rules(self):
        self.write(SYSTEM, FOLD + "\n```\n- an example rule\n```\n")
        self.assertEqual(self.check()["uncited"], [])

    def test_a_row_with_no_evidence_has_not_passed(self):
        self.write(NOTE, note({("AC-2", "phone"): ("pass", "")}))
        self.assertIn("AC-2", self.check()["gate"]["not_passed"])

    def test_a_citation_wrapped_onto_the_next_line_counts(self):
        self.write(SYSTEM, FOLD + f"- Admins see any member's upcoming bookings and cannot cancel any of them.\n  ({SPEC} AC-6)\n")
        got = self.check()
        self.assertEqual(got["uncited"], [])
        self.assertIn("AC-6", [r["ac"] for r in got["folded"]])

    def test_nothing_folded_fails(self):
        self.write(SYSTEM, "# Bookings\n")
        got = self.check()
        self.assertFalse(got["ok"])
        self.assertTrue(any("folded" in p for p in got["problems"]))

    def test_requirement_still_in_progress_fails(self):
        req = self.project / "docs/requirements"
        (req / "done/R4-my-bookings.md").rename(req / "in-progress/R4-my-bookings.md")
        got = self.check()
        self.assertEqual(got["requirement_in_progress"], ["docs/requirements/in-progress/R4-my-bookings.md"])
        self.assertFalse(got["ok"])

    def test_gate_only_ignores_the_fold(self):
        self.write(SYSTEM, "# Bookings\n")
        req = self.project / "docs/requirements"
        (req / "done/R4-my-bookings.md").rename(req / "in-progress/R4-my-bookings.md")
        self.assertTrue(self.check(gate_only=True)["ok"])

    def test_desktop_only_widths(self):
        body = "".join(line for line in note().splitlines(True) if "| phone |" not in line)
        self.write(NOTE, body)
        self.assertFalse(self.check()["gate"]["ok"])
        self.assertTrue(self.check(widths=("desktop",))["gate"]["ok"])

    def test_cli(self):
        run = [sys.executable, "-I", str(SCRIPT), "--spec", SPEC, "--note", NOTE, str(self.project)]
        p = subprocess.run(run, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(json.loads(p.stdout)["ok"])
        self.write(NOTE, note({("AC-4", "phone"): ("fail", "cut off")}))
        p = subprocess.run(run + ["--gate-only"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        p = subprocess.run([sys.executable, "-I", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)


class NoBrowserWalk(ArchiveCheckTest):
    """A UI feature in a project that does not walk each feature in the browser (whole-branch review, 2026-12-31)."""

    def profile(self, c1, h5=None):
        text = f"status: approved\nanswers:\n  C1:\n    value: '{c1}'\n    source: user\n"
        if h5:
            text += f"  H5:\n    value: '{h5}'\n    source: user\n"
        self.write("project-profile.yaml", text)

    def gate(self):
        return archive_check.check(self.project, SPEC, "-", gate_only=True)

    def test_web_app_walking_each_feature_needs_the_note(self):
        self.profile("Yes", "Yes, after every testable feature")
        self.assertFalse(self.gate()["gate"]["ok"])

    def test_h5_unset_defaults_to_walking_each_feature(self):
        self.profile("Yes")
        self.assertFalse(self.gate()["gate"]["ok"])

    def test_only_for_ui_phases_still_walks_a_ui_feature(self):
        self.profile("Yes", "Only for UI phases")
        self.assertFalse(self.gate()["gate"]["ok"])

    def test_no_web_app_needs_no_note(self):
        self.profile("No")
        got = self.gate()
        self.assertTrue(got["gate"]["ok"], got["problems"])
        self.assertTrue(any("C1" in w for w in got["warnings"]), got["warnings"])

    def test_browser_checks_later_need_no_note(self):
        for h5 in ("Only before release", "No", "Yes, after every phase"):
            with self.subTest(h5=h5):
                self.profile("Yes", h5)
                got = self.gate()
                self.assertTrue(got["gate"]["ok"], got["problems"])
                self.assertTrue(any("H5" in w for w in got["warnings"]), got["warnings"])

    def test_no_profile_keeps_the_strict_rule(self):
        (self.project / "project-profile.yaml").unlink()
        self.assertFalse(self.gate()["gate"]["ok"])

    def test_a_note_given_is_still_checked(self):
        self.profile("Yes", "Only before release")
        self.write(NOTE, note().replace("| AC-4 | Member | phone | pass", "| AC-4 | Member | phone | fail"))
        self.assertFalse(self.check(gate_only=True)["gate"]["ok"])


class OptionText(unittest.TestCase):
    """PR #181 review: the H5 options archive_check.py names are copied from data/questionnaire.yaml."""

    def test_walk_options_are_real_h5_options(self):
        text = (ROOT / "data" / "questionnaire.yaml").read_text()
        block = text.split('id: "H5"', 1)[1].split("- id:", 1)[0]
        options_line = next(line for line in block.splitlines() if line.strip().startswith("options:"))
        for option in archive_check.WALKS_EACH_FEATURE:
            with self.subTest(option=option):
                self.assertIn(f'"{option}"', options_line)


if __name__ == "__main__":
    unittest.main()
