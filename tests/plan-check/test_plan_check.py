"""Tests for skills/plan-check/scripts/plan_check.py."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "plan-check" / "scripts" / "plan_check.py"
SPEC_FIXTURE = ROOT / "tests" / "discuss" / "fixtures" / "complete"
SPEC_REL = "docs/superpowers/specs/2026-12-30-booking-list-design.md"
sys.path.insert(0, str(SCRIPT.parent))

from plan_check import check  # noqa: E402

SPEC = (SPEC_FIXTURE / SPEC_REL).read_text()


def task(n, criteria, verify=True, body=""):
    lines = [f"### Task {n}: Part {n}", "", f"**Criteria:** {criteria}" if criteria else "", "", body]
    if verify:
        lines += ["- [ ] **Step 2: Run the tests**", "", "Run: `pytest tests/test_bookings.py -v`", "Expected: PASS", ""]
    return "\n".join(lines) + "\n"


HEADER = f"# Booking list Implementation Plan\n\n**Goal:** Bookings.\n\n**Spec:** {SPEC_REL}\n\n---\n\n"
COMPLETE = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5") + task(3, "AC-6, AC-7, AC-8")


class Coverage(unittest.TestCase):
    def test_complete_plan_passes(self):
        r = check(COMPLETE, SPEC)
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(r["uncovered"], [])
        self.assertEqual([t["criteria"] for t in r["tasks"]], [["AC-1", "AC-2"], ["AC-3", "AC-4", "AC-5"], ["AC-6", "AC-7", "AC-8"]])

    def test_uncovered_criterion(self):
        r = check(HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5") + task(3, "AC-6, AC-7"), SPEC)
        self.assertFalse(r["ok"])
        self.assertEqual(r["uncovered"], ["AC-8"])

    def test_unknown_criterion(self):
        r = check(COMPLETE + task(4, "AC-12"), SPEC)
        self.assertEqual(r["unknown"], [{"task": 4, "criterion": "AC-12"}])
        self.assertFalse(r["ok"])

    def test_dropped_criterion_needs_no_task_and_cannot_be_cited(self):
        spec = SPEC.replace(
            "- AC-8: When a member confirms a late cancellation, the system shall not ask the payments job to refund it.",
            "- AC-8: (dropped: the payments job is out of scope)",
        )
        r = check(HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5") + task(3, "AC-6, AC-7"), spec)
        self.assertTrue(r["ok"], r["problems"])
        r = check(COMPLETE, spec)
        self.assertEqual(r["unknown"], [{"task": 3, "criterion": "AC-8"}])

    def test_criterion_with_no_verify_step(self):
        plan = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5", verify=False) + task(3, "AC-6, AC-7, AC-8")
        r = check(plan, SPEC)
        self.assertFalse(r["ok"])
        self.assertEqual(r["no_verify"], ["AC-3", "AC-4", "AC-5"])

    def test_another_task_verifying_counts(self):
        plan = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5", verify=False) + task(3, "AC-3, AC-4, AC-5, AC-6, AC-7, AC-8")
        self.assertTrue(check(plan, SPEC)["ok"])

    def test_mentions_outside_the_criteria_line_do_not_count(self):
        body = "Unlike AC-8, this task only lists.\n\n```python\n# AC-8\n```\n"
        r = check(HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5") + task(3, "AC-6, AC-7", body=body), SPEC)
        self.assertEqual(r["uncovered"], ["AC-8"])

    def test_criteria_line_variants(self):
        for line in ("**Criteria:** AC-1 and AC-2", "Criteria: `AC-1`, `AC-2`", "- **Criteria:** AC-1; AC-2"):
            with self.subTest(line=line):
                plan = (
                    HEADER + task(1, "").replace("\n\n\n", f"\n\n{line}\n\n", 1) + task(2, "AC-3, AC-4, AC-5") + task(3, "AC-6, AC-7, AC-8")
                )
                self.assertTrue(check(plan, SPEC)["ok"], check(plan, SPEC)["problems"])

    def test_spec_that_fails_its_own_check(self):
        r = check(COMPLETE, SPEC.replace("## Roles", "Open: who may see it?\n\n## Roles"))
        self.assertFalse(r["ok"])
        self.assertTrue(any("spec" in p for p in r["problems"]), r["problems"])

    def test_plan_with_no_tasks(self):
        r = check(HEADER + "Nothing yet.\n", SPEC)
        self.assertFalse(r["ok"])
        self.assertIn("no tasks (### Task N: headings)", r["problems"])


class Digest(unittest.TestCase):
    def test_no_digest_yet_is_not_a_change(self):
        r = check(COMPLETE, SPEC)
        self.assertFalse(r["digest_changed"])
        self.assertRegex(r["digest"], r"^[0-9a-f]{12}$")

    def test_changed_criterion_text_changes_the_digest(self):
        digest = check(COMPLETE, SPEC)["digest"]
        plan = COMPLETE.replace("**Spec:**", f"<!-- plan-check digest: {digest} -->\n\n**Spec:**")
        self.assertFalse(check(plan, SPEC)["digest_changed"])
        r = check(plan, SPEC.replace("soonest first", "latest first"))
        self.assertTrue(r["digest_changed"])
        self.assertFalse(r["ok"])
        self.assertTrue(any("changed" in p for p in r["problems"]), r["problems"])


class ReviewFindings(unittest.TestCase):
    """Plans the first version passed (skill review, 2026-12-31)."""

    def test_an_expected_fail_alone_is_not_a_verify_step(self):
        red = "Run: `pytest tests/test_bookings.py -v`\nExpected: FAIL (no endpoint)\n"
        plan = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5", verify=False, body=red) + task(3, "AC-6, AC-7, AC-8")
        self.assertEqual(check(plan, SPEC)["no_verify"], ["AC-3", "AC-4", "AC-5"])

    def test_red_then_green_counts(self):
        steps = "Run: `pytest -k x`\nExpected: FAIL\n\nRun: `pytest -k x`\nExpected: PASS\n"
        plan = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5", verify=False, body=steps) + task(3, "AC-6, AC-7, AC-8")
        self.assertTrue(check(plan, SPEC)["ok"])

    def test_an_expected_with_no_run_before_it_does_not_count(self):
        body = "Expected: PASS\n\nRun: `pytest -k x`\n"
        plan = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5", verify=False, body=body) + task(3, "AC-6, AC-7, AC-8")
        self.assertEqual(check(plan, SPEC)["no_verify"], ["AC-3", "AC-4", "AC-5"])

    def test_accepting_a_changed_spec_clears_the_change(self):
        digest = check(COMPLETE, SPEC)["digest"]
        plan = COMPLETE.replace("**Spec:**", f"<!-- plan-check digest: {digest} -->\n\n**Spec:**")
        changed = SPEC.replace("soonest first", "latest first")
        r = check(plan, changed, accept_change=True)
        self.assertTrue(r["digest_changed"])
        self.assertTrue(r["ok"], r["problems"])

    def test_a_markdown_link_spec_line(self):
        from plan_check import spec_path

        self.assertEqual(spec_path(f"**Spec:** [the design]({SPEC_REL})\n"), SPEC_REL)


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        shutil.copytree(SPEC_FIXTURE, self.tmp, dirs_exist_ok=True)
        self.plan = self.tmp / "docs/superpowers/plans/2026-12-31-booking-list.md"
        self.plan.parent.mkdir(parents=True)
        self.plan.write_text(COMPLETE)

    def run_cli(self, *args, cwd=None):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, cwd=cwd)

    def test_finds_the_spec_from_the_plan_folder(self):
        p = self.run_cli(str(self.plan), cwd="/")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(json.loads(p.stdout)["ok"])

    def test_write_digest_is_idempotent(self):
        self.run_cli(str(self.plan), "--write-digest")
        once = self.plan.read_text()
        self.assertIn("<!-- plan-check digest: ", once)
        self.run_cli(str(self.plan), "--write-digest")
        self.assertEqual(self.plan.read_text(), once)
        self.assertEqual(once.count("plan-check digest"), 1)

    def test_problems_exit_1_and_bad_usage_exit_2(self):
        self.plan.write_text(COMPLETE.replace(", AC-8", ""))
        self.assertEqual(self.run_cli(str(self.plan)).returncode, 1)
        self.assertEqual(self.run_cli().returncode, 2)
        self.assertEqual(self.run_cli(str(self.tmp / "missing.md")).returncode, 2)

    def test_missing_spec_line(self):
        self.plan.write_text(COMPLETE.replace(f"**Spec:** {SPEC_REL}", ""))
        p = self.run_cli(str(self.plan))
        self.assertEqual(p.returncode, 1)
        self.assertIn("no **Spec:** line", json.loads(p.stdout)["problems"][0])

    def test_write_digest_only_when_the_check_passes(self):
        self.plan.write_text(COMPLETE.replace(", AC-8", ""))
        self.run_cli(str(self.plan), "--write-digest")
        self.assertNotIn("plan-check digest", self.plan.read_text())

    def test_accept_change_rewrites_the_digest(self):
        self.run_cli(str(self.plan), "--write-digest")
        spec = self.tmp / SPEC_REL
        spec.write_text(spec.read_text().replace("soonest first", "latest first"))
        self.assertEqual(self.run_cli(str(self.plan)).returncode, 1)
        self.assertEqual(self.run_cli(str(self.plan), "--accept-change").returncode, 0)
        self.assertEqual(self.run_cli(str(self.plan)).returncode, 0)


class PrReview(unittest.TestCase):
    """PR #181 review findings (2026-12-31)."""

    def test_prose_starting_with_run_and_expected_is_not_a_verify_step(self):
        prose = "Running the suite is slow here.\nRuntime config is loaded first.\nExpectedly, nothing changes."
        plan = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5", verify=False, body=prose)
        plan += task(3, "AC-6, AC-7, AC-8")
        self.assertIn("AC-3", check(plan, SPEC)["no_verify"])

    def test_run_and_expected_labels_still_count(self):
        for run, expected in (
            ("Run: `pytest`", "Expected: PASS"),
            ("**Run:** `pytest`", "**Expected:** PASS"),
            ("- Run `pytest -v`", "- Expected: 3 passed"),
        ):
            with self.subTest(run=run):
                body = f"{run}\n{expected}"
                plan = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5", verify=False, body=body)
                plan += task(3, "AC-6, AC-7, AC-8")
                self.assertEqual(check(plan, SPEC)["no_verify"], [])


class PrReviewCli(Cli):
    def test_an_unreadable_spec_exits_2(self):
        (self.tmp / SPEC_REL).write_bytes(b"\xff\xfe not utf-8 \xff")
        p = self.run_cli(str(self.plan))
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("cannot read", p.stderr)

    def test_write_digest_keeps_bom_and_crlf(self):
        self.plan.write_bytes(b"\xef\xbb\xbf" + COMPLETE.replace("\n", "\r\n").encode())
        self.run_cli(str(self.plan), "--write-digest")
        data = self.plan.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"plan-check digest", data)
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))


class FinalReview(unittest.TestCase):
    """Lines the whole-branch review counted as coverage (2026-12-31)."""

    def covered(self, extra_line):
        plan = HEADER + task(1, "AC-1, AC-2") + task(2, "AC-3, AC-4, AC-5") + task(3, "AC-6, AC-7", body=extra_line)
        return check(plan, SPEC)

    def test_prose_starting_with_criteria_does_not_cover(self):
        got = self.covered("Criteria handled elsewhere, unlike AC-8 which is out of scope.")
        self.assertIn("AC-8", got["uncovered"])

    def test_a_criteria_note_list_item_does_not_cover(self):
        got = self.covered("- Criteria note: AC-8 is not built here.")
        self.assertIn("AC-8", got["uncovered"])

    def test_an_indented_code_criteria_line_does_not_cover(self):
        got = self.covered("    **Criteria:** AC-8")
        self.assertIn("AC-8", got["uncovered"])

    def test_label_forms_still_cover(self):
        for line in ("**Criteria:** AC-8", "__Criteria:__ AC-8", "Criteria: AC-8", "- **Criteria:** AC-8", "**Criteria**: AC-8"):
            with self.subTest(line=line):
                self.assertNotIn("AC-8", self.covered(line)["uncovered"])


class UiSpecNamed(unittest.TestCase):
    """The UI spec reaches the plan through a **UI spec:** line (whole-branch review, 2026-12-31)."""

    UI = "docs/superpowers/specs/2026-12-31-booking-list-ui-spec.md"

    def test_a_ui_spec_the_plan_does_not_name_is_a_problem(self):
        got = check(COMPLETE, SPEC, SPEC_REL, ui_spec=self.UI)
        self.assertFalse(got["ok"])
        self.assertEqual(got["ui_spec"], self.UI)
        self.assertFalse(got["ui_spec_named"])
        self.assertTrue(any("UI spec" in p for p in got["problems"]), got["problems"])

    def test_a_named_ui_spec_passes(self):
        plan = COMPLETE.replace(f"**Spec:** {SPEC_REL}\n", f"**Spec:** {SPEC_REL}\n**UI spec:** {self.UI}\n")
        got = check(plan, SPEC, SPEC_REL, ui_spec=self.UI)
        self.assertTrue(got["ok"], got["problems"])
        self.assertTrue(got["ui_spec_named"])

    def test_no_ui_spec_needs_no_line(self):
        got = check(COMPLETE, SPEC, SPEC_REL)
        self.assertTrue(got["ok"], got["problems"])
        self.assertIsNone(got["ui_spec"])

    def test_the_cli_finds_the_ui_spec_by_topic_not_date(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(SPEC_FIXTURE / "docs", root / "docs")
            (root / self.UI).write_text("# Booking list: UI spec\n")
            plan = root / "docs/superpowers/plans/plan.md"
            plan.parent.mkdir(parents=True, exist_ok=True)
            plan.write_text(COMPLETE)
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), str(plan)], capture_output=True, text=True, cwd=root)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertTrue(json.loads(r.stdout)["ui_spec"].endswith("2026-12-31-booking-list-ui-spec.md"))
            plan.write_text(COMPLETE.replace(f"**Spec:** {SPEC_REL}\n", f"**Spec:** {SPEC_REL}\n**UI spec:** {self.UI}\n"))
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), str(plan)], capture_output=True, text=True, cwd=root)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
