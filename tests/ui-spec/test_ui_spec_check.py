"""Tests for skills/ui-spec/scripts/ui_spec_check.py."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = ROOT / "skills" / "ui-spec" / "scripts" / "ui_spec_check.py"
sys.path.insert(0, str(SCRIPT.parent))
import ui_spec_check  # noqa: E402

SPEC = (ROOT / "tests/chrome-verify/fixtures/unwalked/docs/superpowers/specs/2026-12-30-booking-list-design.md").read_text()

SCREEN = """## Screen: {name}

Source: design-system/climbing-gym/MASTER.md
Criteria: {criteria}

### Layout

One column, max 720 px; at phone width the rows stack.

### Components

- Booking row: class name, start time (gym local), Cancel booking button (spec Copy: cancel button).

### States

- Empty: centred text, spec States "Empty".
- Loading: spinner in place of the list.

### Accessibility

- The dialog traps focus; Escape closes it.
"""


def ui(*screens, head="# My bookings: UI spec\n\nSpec: docs/superpowers/specs/2026-12-30-booking-list-design.md\n\n"):
    return head + "\n".join(screens)


class UiSpecCheckTest(unittest.TestCase):
    def check(self, text, name="2026-12-31-booking-list-ui-spec.md"):
        return ui_spec_check.check(text, SPEC, name)

    def test_a_complete_file_passes(self):
        got = self.check(ui(SCREEN.format(name="My bookings", criteria="AC-1, AC-2, AC-4")))
        self.assertTrue(got["ok"], got["problems"])
        self.assertEqual(got["screens"], ["My bookings"])

    def test_no_screens_fails(self):
        got = self.check(ui())
        self.assertFalse(got["ok"])
        self.assertEqual(got["screens"], [])

    def test_a_screen_with_no_source_fails(self):
        text = ui(SCREEN.format(name="My bookings", criteria="AC-1").replace("Source: design-system/climbing-gym/MASTER.md\n", ""))
        self.assertEqual(self.check(text)["no_source"], ["My bookings"])

    def test_an_empty_source_fails(self):
        text = ui(SCREEN.format(name="My bookings", criteria="AC-1").replace("design-system/climbing-gym/MASTER.md", ""))
        self.assertEqual(self.check(text)["no_source"], ["My bookings"])

    def test_a_missing_states_heading_fails(self):
        text = ui(SCREEN.format(name="My bookings", criteria="AC-1").replace("### States", "### Looks"))
        got = self.check(text)
        self.assertEqual(got["missing_headings"], [{"screen": "My bookings", "heading": "States"}])

    def test_headings_are_checked_per_screen(self):
        second = SCREEN.format(name="Cancel dialog", criteria="AC-4").replace("### Accessibility", "### Notes")
        got = self.check(ui(SCREEN.format(name="My bookings", criteria="AC-1"), second))
        self.assertEqual(got["missing_headings"], [{"screen": "Cancel dialog", "heading": "Accessibility"}])

    def test_citing_an_unknown_criterion_fails(self):
        got = self.check(ui(SCREEN.format(name="My bookings", criteria="AC-1, AC-14")))
        self.assertEqual(got["unknown_ac"], [{"screen": "My bookings", "ac": "AC-14"}])

    def test_a_screen_with_no_criteria_line_fails(self):
        text = ui(SCREEN.format(name="My bookings", criteria="AC-1").replace("Criteria: AC-1\n", ""))
        self.assertEqual(self.check(text)["no_criteria"], ["My bookings"])

    def test_an_open_line_fails(self):
        text = ui(SCREEN.format(name="My bookings", criteria="AC-1") + "\nOpen: which spinner?\n")
        self.assertEqual(self.check(text)["open"], ["which spinner?"])

    def test_an_open_line_in_a_fence_is_ignored(self):
        text = ui(SCREEN.format(name="My bookings", criteria="AC-1") + "\n```\nOpen: example\n```\n")
        self.assertTrue(self.check(text)["ok"])

    def test_restating_the_specs_copy_fails(self):
        text = ui(
            SCREEN.format(name="My bookings", criteria="AC-1") + '\nThe warning reads "Cancelling now loses this class from your pack."\n'
        )
        self.assertEqual(self.check(text)["restated_copy"], ["Cancelling now loses this class from your pack."])

    def test_a_spec_with_no_criteria_fails(self):
        got = ui_spec_check.check(ui(SCREEN.format(name="My bookings", criteria="AC-1")), "# Notes\n", "x-ui-spec.md")
        self.assertFalse(got["ok"])
        self.assertTrue(any("spec" in p for p in got["problems"]))

    def test_an_empty_criteria_line_fails(self):
        got = self.check(ui(SCREEN.format(name="My bookings", criteria="none")))
        self.assertEqual(got["no_criteria"], ["My bookings"])

    def test_a_placeholder_source_fails(self):
        for placeholder in ("(who, date)", "TBD", "..."):
            text = ui(SCREEN.format(name="My bookings", criteria="AC-1").replace("design-system/climbing-gym/MASTER.md", placeholder))
            self.assertEqual(self.check(text)["no_source"], ["My bookings"], placeholder)

    def test_an_empty_heading_fails(self):
        text = ui(SCREEN.format(name="My bookings", criteria="AC-1").replace("- The dialog traps focus; Escape closes it.\n", ""))
        self.assertEqual(self.check(text)["missing_headings"], [{"screen": "My bookings", "heading": "Accessibility"}])

    def test_an_open_mid_line_or_in_a_table_fails(self):
        for extra in (
            "\nThe spinner (Open: which one?) is shown.\n",
            "\n| State | Look |\n|---|---|\n| Error | Open: banner or toast? |\n",
        ):
            got = self.check(ui(SCREEN.format(name="My bookings", criteria="AC-1") + extra))
            self.assertEqual(len(got["open"]), 1, extra)

    def test_restated_copy_in_single_or_curly_quotes_or_without_its_stop_fails(self):
        for quoted in ("'Cancelling now loses this class from your pack.'", "\u201cNo upcoming bookings\u201d"):
            got = self.check(ui(SCREEN.format(name="My bookings", criteria="AC-1") + f"\nIt says {quoted}\n"))
            self.assertEqual(len(got["restated_copy"]), 1, quoted)

    def test_the_file_name_must_end_in_ui_spec(self):
        got = self.check(ui(SCREEN.format(name="My bookings", criteria="AC-1")), name="2026-12-31-booking-list-design.md")
        self.assertFalse(got["ok"])
        self.assertTrue(any("-ui-spec.md" in p for p in got["problems"]))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            spec = Path(d) / "spec.md"
            spec.write_text(SPEC)
            good = Path(d) / "2026-12-31-booking-list-ui-spec.md"
            good.write_text(ui(SCREEN.format(name="My bookings", criteria="AC-1")))
            p = subprocess.run([sys.executable, "-I", str(SCRIPT), str(good), "--spec", str(spec)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue(json.loads(p.stdout)["ok"])
            bad = Path(d) / "notes.md"
            bad.write_text(good.read_text())
            p = subprocess.run([sys.executable, "-I", str(SCRIPT), str(bad), "--spec", str(spec)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            p = subprocess.run([sys.executable, "-I", str(SCRIPT)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
