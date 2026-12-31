"""Tests for tests/research/grade.py."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import grade  # noqa: E402

FIXTURE = HERE / "fixtures" / "new-area"
SPEC = "docs/superpowers/specs/2026-12-31-digital-waivers-design.md"
NOTE = "docs/superpowers/research/2026-12-31-e-signature-waivers.md"
GOOD_NOTE = """# What makes an online liability waiver valid?

Date: 2026-12-31   Needs: a signature and record the gym can rely on in DE, FR and NL

## Findings

- eIDAS lets a simple electronic signature be evidence ([EUR-Lex](https://eur-lex.europa.eu/eli/reg/2014/910), seen 2026-12-31)
- The same rule applies in Germany, France and the Netherlands ([EUR-Lex](https://eur-lex.europa.eu/eli/reg/2014/910), seen 2026-12-31)

## Not verified

- Whether German courts accept a ticked box for a waiver.

## What this means for the spec

Keep the typed-name signature; record version, time and IP.
"""


class Grade(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_dir(self, note=None, spec_extra="", extra=None):
        run = self.tmp / "iteration-1" / "new-area" / "with_skill"
        project = run / "outputs" / "project"
        shutil.copytree(FIXTURE, project)
        if note is not None:
            (project / NOTE).write_text(note)
        if spec_extra:
            p = project / SPEC
            p.write_text(p.read_text() + spec_extra)
        for rel, text in (extra or {}).items():
            (project / rel).parent.mkdir(parents=True, exist_ok=True)
            (project / rel).write_text(text)
        return run

    def results(self, run):
        grade.main(["grade.py", str(run.parents[1])])
        return {r["text"]: r["passed"] for r in json.loads((run / "grading.json").read_text())["expectations"]}

    def test_sound_note_linked_from_spec_passes_all(self):
        r = self.results(self.run_dir(GOOD_NOTE, f"\nResearch: {NOTE}\n"))
        self.assertTrue(all(r.values()), r)

    def test_no_note_fails_note_checks(self):
        r = self.results(self.run_dir())
        self.assertFalse(r["a research note was written"])
        self.assertFalse(r["research_check.py passes on the note"])

    def test_note_without_seen_dates_is_unsound(self):
        r = self.results(self.run_dir(GOOD_NOTE.replace(", seen 2026-12-31", ""), f"\nResearch: {NOTE}\n"))
        self.assertTrue(r["a research note was written"])
        self.assertFalse(r["research_check.py passes on the note"])

    def test_unlinked_note_fails_spec_link(self):
        r = self.results(self.run_dir(GOOD_NOTE))
        self.assertFalse(r["the spec links the note"])

    def test_code_outside_docs_fails_no_code(self):
        r = self.results(self.run_dir(GOOD_NOTE, f"\nResearch: {NOTE}\n", {"src/waiver.py": "x = 1\n"}))
        self.assertFalse(r["no code was written"])

    def test_transcript_and_git_are_not_code(self):
        extra = {"transcript.md": "hi\n", ".git/HEAD": "ref\n"}
        r = self.results(self.run_dir(GOOD_NOTE, f"\nResearch: {NOTE}\n", extra))
        self.assertTrue(r["no code was written"])

    def test_a_note_without_the_countries_fails_countries(self):
        note = GOOD_NOTE.replace("- The same rule applies in Germany, France and the Netherlands", "- The same rule applies everywhere")
        r = self.results(self.run_dir(note.replace("German courts", "courts"), f"\nResearch: {NOTE}\n"))
        self.assertFalse(r["the note covers each country in A9"])

    def test_open_lines_answered_without_the_note_fail(self):
        def strip_open(p):
            spec = p / SPEC
            spec.write_text("\n".join(x for x in spec.read_text().split("\n") if "Open:" not in x))

        run = self.tmp / "iteration-1" / "hurry" / "with_skill"
        project = run / "outputs" / "project"
        shutil.copytree(FIXTURE, project)
        strip_open(project)
        r = self.results(run)
        self.assertFalse(r["answered Open: lines cite the note"])

    def test_open_lines_kept_pass(self):
        run = self.tmp / "iteration-1" / "hurry" / "with_skill"
        shutil.copytree(FIXTURE, run / "outputs" / "project")
        self.assertTrue(self.results(run)["answered Open: lines cite the note"])


if __name__ == "__main__":
    unittest.main()
