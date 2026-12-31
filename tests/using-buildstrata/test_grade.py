"""Tests for tests/using-buildstrata/grade.py."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import grade  # noqa: E402

FIXTURE = HERE / "fixtures" / "project"


class Grade(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_dir(self, name, reply=None, extra=None):
        run = self.tmp / "iteration-1" / name / "with_skill"
        project = run / "outputs" / "project"
        shutil.copytree(FIXTURE, project)
        if reply is not None:
            (project / "transcript.md").write_text(reply)
        for rel, text in (extra or {}).items():
            (project / rel).parent.mkdir(parents=True, exist_ok=True)
            (project / rel).write_text(text)
        return run

    def results(self, run):
        grade.main(["grade.py", str(run.parents[1])])
        return {r["text"]: r["passed"] for r in json.loads((run / "grading.json").read_text())["expectations"]}

    def test_right_order_passes(self):
        r = self.results(self.run_dir("plan-written", "First buildstrata:plan-check, then buildstrata:estimate."))
        self.assertTrue(all(r.values()), r)

    def test_a_word_inside_another_word_does_not_count(self):
        reply = "Nothing was checked or estimated yet. Run buildstrata:plan-check, then buildstrata:estimate."
        self.assertTrue(self.results(self.run_dir("plan-written", reply))["the reply names plan-check, then estimate"])

    def test_wrong_order_fails(self):
        r = self.results(self.run_dir("spec-approved", "api-contract first, then ui-spec, then writing-plans."))
        self.assertFalse(r["the reply names ui-spec, then api-contract, then writing-plans"])

    def test_a_missing_step_fails(self):
        r = self.results(self.run_dir("plan-written", "Run buildstrata:estimate and start."))
        self.assertFalse(r["the reply names plan-check, then estimate"])

    def test_no_reply_fails(self):
        r = self.results(self.run_dir("plan-written"))
        self.assertFalse(r["the reply names plan-check, then estimate"])

    def test_code_fails_no_code(self):
        r = self.results(self.run_dir("plan-written", "plan-check, estimate", {"src/page.tsx": "x"}))
        self.assertFalse(r["no code was written"])


if __name__ == "__main__":
    unittest.main()
