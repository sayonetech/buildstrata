"""Tests for skills/research/scripts/research_check.py."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "research" / "scripts" / "research_check.py"
sys.path.insert(0, str(SCRIPT.parent))

from research_check import check  # noqa: E402

NOTE_REL = "docs/superpowers/research/2026-12-31-late-cancel-rules.md"

GOOD = """# How do climbing gyms handle late cancellations?

Date: 2026-12-31   Needs: a cancel window and fee rule members accept, legal in the EU

## Findings

- Most gyms use a 2 to 12 hour window ([Gym A rules](https://example.org/a), seen 2026-12-30)
- EU consumer law allows a fee if it is stated before booking ([EUR-Lex](https://eur-lex.europa.eu/x), seen 2026-12-31)

## Not verified

- Whether members read the rule before booking.

## What this means for the spec

The spec needs the window and the fee shown before the member books.
"""

SPEC = f"""# My bookings

Research: [{NOTE_REL}]({NOTE_REL.split("/")[-1]})

## Acceptance criteria

AC-1: WHEN a member opens My bookings THE SYSTEM SHALL list their bookings.
"""


def replace(text, old, new):
    assert old in text, old
    return text.replace(old, new)


class SoundNote(unittest.TestCase):
    def test_good_note_passes(self):
        r = check(GOOD)
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(r["findings"], 2)

    def test_good_note_and_linking_spec_pass(self):
        r = check(GOOD, SPEC, NOTE_REL)
        self.assertTrue(r["ok"], r["problems"])
        self.assertTrue(r["spec_links_note"])

    def test_not_verified_may_say_none(self):
        r = check(replace(GOOD, "- Whether members read the rule before booking.", "None."))
        self.assertTrue(r["ok"], r["problems"])


class Findings(unittest.TestCase):
    def test_finding_without_link_is_a_problem(self):
        r = check(replace(GOOD, "([Gym A rules](https://example.org/a), seen 2026-12-30)", "(seen 2026-12-30)"))
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["unlinked"]), 1)

    def test_finding_without_seen_date_is_a_problem(self):
        r = check(replace(GOOD, ", seen 2026-12-30)", ")"))
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["undated"]), 1)

    def test_seen_date_after_note_date_is_a_problem(self):
        r = check(replace(GOOD, "seen 2026-12-30", "seen 2027-01-05"))
        self.assertFalse(r["ok"])
        self.assertTrue(any("after" in p for p in r["problems"]))

    def test_invalid_seen_date_is_a_problem(self):
        r = check(replace(GOOD, "seen 2026-12-30", "seen 2026-13-40"))
        self.assertFalse(r["ok"])

    def test_no_findings_is_a_problem(self):
        start = GOOD.index("- Most gyms")
        end = GOOD.index("## Not verified")
        r = check(GOOD[:start] + GOOD[end:])
        self.assertFalse(r["ok"])
        self.assertEqual(r["findings"], 0)

    def test_link_that_is_not_web_is_not_a_link(self):
        r = check(replace(GOOD, "https://example.org/a", "notes.md"))
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["unlinked"]), 1)

    def test_bullets_inside_a_code_fence_are_not_findings(self):
        fenced = replace(GOOD, "## Not verified", "```\n- not a finding\n```\n\n## Not verified")
        r = check(fenced)
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(r["findings"], 2)

    def test_continuation_line_carries_the_link(self):
        wrapped = replace(
            GOOD,
            "- Most gyms use a 2 to 12 hour window ([Gym A rules](https://example.org/a), seen 2026-12-30)",
            "- Most gyms use a 2 to 12 hour window\n  ([Gym A rules](https://example.org/a), seen 2026-12-30)",
        )
        r = check(wrapped)
        self.assertTrue(r["ok"], r["problems"])


class Sections(unittest.TestCase):
    def test_missing_title_is_a_problem(self):
        r = check(GOOD.replace("# How do climbing gyms handle late cancellations?\n", "", 1))
        self.assertFalse(r["ok"])

    def test_missing_date_is_a_problem(self):
        r = check(replace(GOOD, "Date: 2026-12-31   ", ""))
        self.assertFalse(r["ok"])
        self.assertTrue(any("Date" in p for p in r["problems"]))

    def test_missing_needs_is_a_problem(self):
        r = check(replace(GOOD, "   Needs: a cancel window and fee rule members accept, legal in the EU", ""))
        self.assertFalse(r["ok"])
        self.assertTrue(any("Needs" in p for p in r["problems"]))

    def test_needs_on_its_own_line_is_fine(self):
        r = check(replace(GOOD, "   Needs:", "\nNeeds:"))
        self.assertTrue(r["ok"], r["problems"])

    def test_missing_not_verified_is_a_problem(self):
        r = check(replace(GOOD, "## Not verified\n\n- Whether members read the rule before booking.\n\n", ""))
        self.assertFalse(r["ok"])
        self.assertIn("Not verified", " ".join(r["problems"]))

    def test_empty_not_verified_is_a_problem(self):
        r = check(replace(GOOD, "- Whether members read the rule before booking.\n", ""))
        self.assertFalse(r["ok"])

    def test_missing_spec_meaning_is_a_problem(self):
        cut = GOOD.index("## What this means")
        r = check(GOOD[:cut])
        self.assertFalse(r["ok"])
        self.assertIn("What this means for the spec", " ".join(r["problems"]))


class SpecLink(unittest.TestCase):
    def test_spec_that_does_not_link_the_note_is_a_problem(self):
        r = check(GOOD, SPEC.replace(NOTE_REL, "elsewhere").replace("2026-12-31-late-cancel-rules.md", "x"), NOTE_REL)
        self.assertFalse(r["ok"])
        self.assertFalse(r["spec_links_note"])

    def test_spec_naming_the_note_file_counts(self):
        spec = "# My bookings\n\nSee 2026-12-31-late-cancel-rules.md for the window.\n"
        r = check(GOOD, spec, NOTE_REL)
        self.assertTrue(r["spec_links_note"], r["problems"])

    def test_no_spec_given_leaves_link_unknown(self):
        self.assertIsNone(check(GOOD)["spec_links_note"])


FIRST = "- Most gyms use a 2 to 12 hour window ([Gym A rules](https://example.org/a), seen 2026-12-30)\n"


class ReviewFindings(unittest.TestCase):
    """skill-reviewer findings on research_check.py (2026-12-31)."""

    def bad(self, note):
        got = check(note)
        self.assertFalse(got["ok"], got)
        return got

    def test_a_numbered_finding_without_a_source_fails(self):
        self.bad(replace(GOOD, FIRST, FIRST + "1. Fees above 10 EUR are unlawful in France.\n"))

    def test_a_plain_paragraph_in_findings_fails(self):
        self.bad(replace(GOOD, FIRST, FIRST + "\nFees above 10 EUR are unlawful in France.\n\n"))

    def test_a_nested_sub_bullet_without_a_source_fails(self):
        self.bad(replace(GOOD, FIRST, FIRST + "  - In France the fee is capped at 10 EUR.\n"))

    def test_a_subheading_in_findings_is_fine(self):
        got = check(replace(GOOD, "## Findings\n\n", "## Findings\n\n### Gyms\n\n"))
        self.assertTrue(got["ok"], got["problems"])

    def test_a_second_findings_section_is_checked_too(self):
        extra = "\n## Findings\n\n- Fees above 10 EUR are unlawful in France.\n"
        self.bad(GOOD + extra)

    def test_seen_written_other_ways_counts(self):
        for form in ("seen 2026-12-30).", "seen: 2026-12-30)", "seen on 2026-12-30)", "seen **2026-12-30**)"):
            with self.subTest(form=form):
                got = check(replace(GOOD, "seen 2026-12-30)", form))
                self.assertTrue(got["ok"], got["problems"])

    def test_every_seen_date_is_checked(self):
        line = "- Two sources ([A](https://example.org/a), seen 2026-12-30; [B](https://example.org/b), seen 2027-01-05)\n"
        self.bad(replace(GOOD, FIRST, line))

    def test_link_forms_that_count(self):
        for link in ('[A](https://example.org/a "title")', "(https://example.org/a", "[A][a]"):
            with self.subTest(link=link):
                note = replace(GOOD, "[Gym A rules](https://example.org/a)", link)
                if "[a]" in link:
                    note += "\n[a]: https://example.org/a\n"
                got = check(note)
                self.assertTrue(got["ok"], got["problems"])

    def test_a_placeholder_link_does_not_count(self):
        self.bad(replace(GOOD, "https://example.org/a", "https://..."))

    def test_an_undefined_reference_link_does_not_count(self):
        self.bad(replace(GOOD, "[Gym A rules](https://example.org/a)", "[Gym A rules][nope]"))

    def test_none_sourced_is_an_honest_exit(self):
        note = GOOD.split("## Findings")[0] + "## Findings\n\nNone sourced.\n" + "## Not verified" + GOOD.split("## Not verified")[1]
        got = check(note)
        self.assertTrue(got["ok"], got["problems"])
        self.assertTrue(got["none_sourced"])
        self.assertEqual(got["findings"], 0)

    def test_none_sourced_needs_the_not_verified_points(self):
        note = GOOD.split("## Findings")[0] + "## Findings\n\nNone sourced.\n\n## Not verified\n\nNone.\n"
        note += "\n## What this means for the spec\n\nNothing yet.\n"
        self.bad(note)

    def test_needs_on_its_own_with_nothing_after_fails(self):
        self.bad(replace(GOOD, "Needs: a cancel window and fee rule members accept, legal in the EU", "Needs:"))


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True)

    def write(self, root, rel, text):
        p = Path(root) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def test_exit_0_and_json_on_a_sound_note(self):
        with tempfile.TemporaryDirectory() as d:
            note = self.write(d, NOTE_REL, GOOD)
            spec = self.write(d, "docs/superpowers/specs/2026-12-31-my-bookings-design.md", SPEC)
            r = self.run_cli(str(note), "--spec", str(spec))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(json.loads(r.stdout)["ok"])

    def test_exit_1_on_problems(self):
        with tempfile.TemporaryDirectory() as d:
            note = self.write(d, NOTE_REL, replace(GOOD, ", seen 2026-12-30)", ")"))
            r = self.run_cli(str(note))
            self.assertEqual(r.returncode, 1)
            self.assertFalse(json.loads(r.stdout)["ok"])

    def test_exit_2_on_a_missing_file(self):
        r = self.run_cli("/nonexistent/note.md")
        self.assertEqual(r.returncode, 2)

    def test_exit_2_on_bad_usage(self):
        self.assertEqual(self.run_cli().returncode, 2)

    def test_bom_is_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "n.md"
            p.write_bytes("\ufeff".encode() + GOOD.encode())
            r = self.run_cli(str(p))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
