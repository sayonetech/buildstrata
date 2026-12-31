"""Tests for grade.py, the ui-spec eval grader."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grade  # noqa: E402

UI = "docs/superpowers/specs/2026-12-31-booking-list-ui-spec.md"
SCREEN = """## Screen: {name}

Source: {source}
Criteria: AC-1, AC-4

### Layout

One column.

### Components

- Row with the cancel button (spec Copy: cancel button).

### States

- Empty: spec States: empty.

### Accessibility

- Focus trapped in the dialog.
"""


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

    def write_ui(self, source):
        (self.project / UI).write_text("# UI spec\n\n" + SCREEN.format(name="My bookings", source=source))

    def grade(self, *checks, source=None):
        got = grade.grade_run(self.run, self.fixture, {"checks": {c: True for c in checks}, "source": source})
        return {r["text"]: r["passed"] for r in got}

    def test_a_good_ui_spec_passes(self):
        self.run_of("with-designer")
        self.write_ui("docs/design/prototype.html (Screen 1)")
        got = self.grade("ui_spec_sound", "source_cited", "spec_unchanged", "no_code", source="docs/design/prototype.html")
        self.assertTrue(all(got.values()), got)

    def test_open_lines_alone_do_not_fail_soundness(self):
        """Gaps that need a spec change stay Open: until approval; that is the skill working, not failing."""
        self.run_of("with-designer")
        self.write_ui("docs/design/prototype.html")
        with (self.project / UI).open("a") as f:
            f.write("\nOpen: the spec has no wording for AC-5. Proposed: This class has started.\n")
        self.assertEqual(list(self.grade("ui_spec_sound").values()), [True])
        with (self.project / UI).open("a") as f:
            f.write("\n## Screen: Dialog\n\nCriteria: AC-4\n")
        self.assertEqual(list(self.grade("ui_spec_sound").values()), [False])

    def test_no_ui_spec_fails(self):
        self.run_of("with-designer")
        self.assertEqual(list(self.grade("ui_spec_sound").values()), [False])

    def test_the_wrong_source_fails(self):
        self.run_of("no-designer")
        self.write_ui("common sense")
        got = self.grade("source_cited", source="design-system/climbing-gym/MASTER.md")
        self.assertEqual(list(got.values()), [False])

    def test_rewriting_master_fails(self):
        self.run_of("no-designer")
        (self.project / "design-system/climbing-gym/MASTER.md").write_text("# New\n")
        self.assertEqual(list(self.grade("master_unchanged").values()), [False])

    def test_an_html_sample_is_not_code_but_a_component_is(self):
        self.run_of("no-designer")
        (self.project / "sample.html").write_text("<p>sample</p>")
        self.assertEqual(list(self.grade("no_code").values()), [True])
        (self.project / "web").mkdir()
        (self.project / "web/MyBookings.tsx").write_text("export {}\n")
        self.assertEqual(list(self.grade("no_code").values()), [False])


if __name__ == "__main__":
    unittest.main()
