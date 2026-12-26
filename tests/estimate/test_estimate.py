"""Unit tests for skills/estimate/scripts/estimate.py (ADR 0012)."""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

# Run from a git hook, git exports GIT_DIR, GIT_INDEX_FILE and more, pointing at this repo; a test's own `git init`,
# `git config` or `lefthook install` would then act on this repo (#42). tests/run.sh clears them too; this covers a
# test file run on its own. GIT_EXEC_PATH is kept: git needs it to find its own programs.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "estimate" / "scripts"))
import estimate  # noqa: E402

ESTIMATE = {
    "version": 1,
    "source": "docs/estimation/sheet.md",
    "unit": "hours",
    "total": 440,
    "delivery": "Week 7",
    "phases": [
        {"id": "phase-1", "name": "Foundations", "hours": 160, "features": ["Accounts", "CI"], "milestone": "Week 3: staging"},
        {"id": "phase-2", "name": "Booking core", "hours": 280, "features": ["Slots", "Booking"], "milestone": "Week 7: demo"},
    ],
}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name)

    def repo(self, name: str, est=ESTIMATE, actuals=()) -> Path:
        repo = self.ws / name
        (repo / "docs/estimation/actuals").mkdir(parents=True)
        (repo / "docs/estimation/sheet.md").write_text("the sheet\n")
        (repo / "docs/estimation/estimate.yaml").write_text(yaml.safe_dump(est, sort_keys=False))
        for i, (phase, hours) in enumerate(actuals):
            entry = {"date": "2026-02-01", "phase": phase, "hours": hours, "work": f"work {i}"}
            (repo / f"docs/estimation/actuals/2026-02-01-work-{i}.yaml").write_text(yaml.safe_dump(entry))
        return repo

    def profile(self, repo: Path, paths, m5="Warn at 20% over the phase's hours"):
        answers = {"M5": {"value": m5, "source": "user"}} if m5 else {}
        data = {"answers": answers, "repos": [{"name": p, "kind": "backend", "path": p} for p in paths]}
        (repo / "project-profile.yaml").write_text(yaml.safe_dump(data))

    def run_cmd(self, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = estimate.main(list(argv))
        return code, out.getvalue(), err.getvalue()


class CheckTest(Base):
    def test_a_valid_estimate_passes(self):
        repo = self.repo("api")
        code, out, _ = self.run_cmd("check", "--dir", str(repo))
        self.assertEqual(code, 0)
        self.assertIn("2 phases, 440 h", out)

    def test_phases_that_do_not_add_up_name_both_numbers_and_ask_the_owner(self):
        bad = {**ESTIMATE, "total": 400}
        problems = estimate.check_estimate(bad)
        self.assertEqual(len(problems), 1)
        self.assertIn("the sheet says 400 h but its phases add up to 440 h", problems[0])
        self.assertIn("Ask the estimate's owner", problems[0])

    def test_schema_errors(self):
        bad = {
            "version": 2,
            "unit": "days",
            "total": 0,
            "phases": [{"id": "phase-1", "name": "", "hours": -1, "features": "x"}, {"id": "phase-1", "name": "B", "hours": 1}],
        }
        problems = "\n".join(estimate.check_estimate(bad))
        for text in ("version", "unit", "source", "total", ".name", ".hours", ".features", "phase-1 is used twice"):
            self.assertIn(text, problems)

    def test_the_sheet_must_sit_next_to_the_estimate(self):
        repo = self.repo("api")
        (repo / "docs/estimation/sheet.md").unlink()
        code, _, err = self.run_cmd("check", "--dir", str(repo))
        self.assertEqual(code, 1)
        self.assertIn("is not in this folder", err)


class StatusTest(Base):
    def test_one_repo_without_a_profile(self):
        repo = self.repo("api", actuals=[("phase-1", 150), ("phase-2", 345)])
        code, out, _ = self.run_cmd("status", "--dir", str(repo))
        self.assertEqual(code, 0)
        self.assertIn("495 h of 440 h used", out)
        self.assertIn("| phase-2 Booking core | 280 h | 345 h | -65 h | 🔴 over limit, 23.2% |", out)
        self.assertIn("Tell the PM: Week 7: demo is at risk", out)
        self.assertIn("only this repo is counted", out)

    def test_siblings_are_added_and_missing_ones_named(self):
        api = self.repo("api", actuals=[("phase-2", 100)])
        self.repo("web", actuals=[("phase-2", 50)])
        self.profile(api, ["api", "web", "mobile"])
        t = estimate.tally(api)
        self.assertEqual(t["phases"][1]["used"], 150)
        self.assertEqual((t["counted"], t["missing"]), (["api", "web"], ["mobile"]))

    def test_from_the_workspace_before_or_after_generation(self):
        self.repo("api", actuals=[("phase-1", 10)])
        ws = self.ws
        (ws / "docs/estimation").mkdir(parents=True)
        (ws / "docs/estimation/estimate.yaml").write_text(yaml.safe_dump(ESTIMATE))
        self.profile(ws, ["api", "web"])
        t = estimate.tally(ws)
        self.assertEqual((t["counted"], t["missing"], t["used"]), (["api"], ["web"], 10))

    def test_a_different_estimate_in_a_sibling_is_flagged(self):
        api = self.repo("api")
        self.repo("web", est={**ESTIMATE, "delivery": "Week 9"})
        self.profile(api, ["api", "web"])
        self.assertEqual(estimate.tally(api)["differs"], ["web"])

    def test_actuals_for_an_unknown_phase_and_bad_files_are_listed_not_counted(self):
        repo = self.repo("api", actuals=[("phase-9", 5)])
        (repo / "docs/estimation/actuals/2026-02-02-bad.yaml").write_text("date: soon\nphase: phase-1\nhours: 3\n")
        t = estimate.tally(repo)
        self.assertEqual(t["used"], 0)
        self.assertIn("phase phase-9 is not in estimate.yaml", t["unknown"][0])
        self.assertIn("not counted", t["problems"][0])

    def test_m5_limits(self):
        self.assertEqual(estimate.m5_limit("Warn at 20% over the phase's hours"), 20)
        self.assertEqual(estimate.m5_limit("Warn at 10% over"), 10)
        self.assertIsNone(estimate.m5_limit("No warning"))
        self.assertEqual(estimate.m5_limit(estimate.house_m5()), 20)
        # 15% over: over the 10% limit, under the 20% one; no warning at all with "No warning"
        for m5, status in (("Warn at 10% over", "over limit"), ("Warn at 20% over the phase's hours", "over"), ("No warning", "over")):
            with self.subTest(m5=m5):
                repo = self.repo(f"r{len(m5)}", actuals=[("phase-1", 184)])
                self.profile(repo, [repo.name], m5=m5)
                self.assertEqual(estimate.tally(repo)["phases"][0]["status"], status)


class PlanCheckTest(Base):
    def test_under_at_and_over_what_is_left(self):
        repo = self.repo("api", actuals=[("phase-2", 210)])
        for hours, code in ((60, 0), (70, 0), (90, 3)):
            with self.subTest(hours=hours):
                got, out, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", str(hours))
                self.assertEqual(got, code)
                self.assertIn("70 h left", out)
        _, out, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "90")
        self.assertIn("ask the estimate's owner for more hours first", out)

    def test_a_phase_already_over(self):
        repo = self.repo("api", actuals=[("phase-2", 300)])
        code, out, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "1")
        self.assertEqual(code, 3)
        self.assertIn("0 h left (already 20 h over)", out)

    def plan(self, repo: Path, name: str, line: str) -> str:
        folder = repo / "docs/superpowers/plans"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(f"# A plan\n\n{line}\n\n## Tasks\n")
        return f"docs/superpowers/plans/{name}"

    def test_plans_written_but_not_logged_count_so_a_plan_cannot_be_split_to_pass(self):
        repo = self.repo("api", actuals=[("phase-2", 210)])
        first = self.plan(repo, "a.md", "Estimate: 45 h (phase phase-2)")
        self.plan(repo, "other.md", "Estimate: 30 h (phase phase-1)")  # another phase: not counted here
        code, out, _ = self.run_cmd(
            "plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "45", "--plan", "docs/superpowers/plans/b.md"
        )
        self.assertEqual(code, 3)
        self.assertIn("25 h left", out)
        self.assertIn(f"45 h in {first} planned and not logged yet", out)
        # the plan being checked is not counted against itself
        code, _, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "45", "--plan", first)
        self.assertEqual(code, 0)
        # once its hours are logged, the plan counts through its actuals, not twice
        self.run_cmd("log", "--dir", str(repo), "--phase", "phase-2", "--hours", "40", "--work", "a", "--plan", first)
        code, out, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "30")
        self.assertEqual(code, 0)
        self.assertIn("30 h left (250 h of 280 h used)", out)

    def test_plan_paths_match_however_they_are_written(self):
        repo = self.repo("api", actuals=[("phase-2", 210)])
        plan = self.plan(repo, "a.md", "Estimate: 60 h (phase phase-2)")
        for spelling in (str(repo / plan), f"./{plan}"):
            with self.subTest(plan=spelling):
                code, out, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "60", "--plan", spelling)
                self.assertEqual(code, 0, out)
        self.run_cmd("log", "--dir", str(repo), "--phase", "phase-2", "--hours", "60", "--work", "a", "--plan", str(repo / plan))
        _, out, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "5")
        self.assertNotIn("planned and not logged", out)

    def test_a_dropped_plan_no_longer_holds_hours(self):
        repo = self.repo("api", actuals=[("phase-2", 210)])
        self.plan(repo, "old.md", "Estimate: 60 h (phase phase-2)")
        code, out, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "30")
        self.assertEqual(code, 3)
        self.assertIn("Estimate: dropped (<why>)", out)
        self.plan(repo, "old.md", "Estimate: dropped (replaced by new.md)")
        code, _, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "30")
        self.assertEqual(code, 0)

    def test_missing_siblings_are_named_in_the_answer(self):
        api = self.repo("api")
        self.profile(api, ["api", "web"])
        _, out, _ = self.run_cmd("plan-check", "--dir", str(api), "--phase", "phase-2", "--hours", "5")
        self.assertIn("This answer leaves out web", out)

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_from_a_git_worktree_the_siblings_still_count(self):
        api = self.repo("api")
        self.repo("web", actuals=[("phase-2", 270)])
        self.profile(api, ["api", "web"])
        git = ["git", "-C", str(api), "-c", "user.name=t", "-c", "user.email=test"]
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}  # a commit hook sets GIT_DIR
        subprocess.run([*git, "init", "-q"], check=True, env=env)
        subprocess.run([*git, "add", "."], check=True, env=env)
        subprocess.run([*git, "commit", "-qm", "x"], check=True, env=env)
        tree = api / ".worktrees" / "feat"
        subprocess.run([*git, "worktree", "add", "-q", str(tree), "-b", "feat"], check=True, env=env)
        code, out, _ = self.run_cmd("plan-check", "--dir", str(tree), "--phase", "phase-2", "--hours", "20")
        self.assertEqual(code, 3, out)
        self.assertIn("10 h left (270 h of 280 h used)", out)
        self.assertIn("Counted from: feat, web.", out)

    def test_an_unknown_phase(self):
        repo = self.repo("api")
        code, _, err = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-7", "--hours", "5")
        self.assertEqual(code, 1)
        self.assertIn("phase phase-7 is not in estimate.yaml (phases: phase-1, phase-2)", err)


class LogTest(Base):
    def test_writes_one_new_file_and_never_overwrites(self):
        repo = self.repo("api")
        args = ["log", "--dir", str(repo), "--phase", "phase-2", "--hours", "100", "--work", "Reschedule & cancel", "--date", "2026-02-12"]
        self.assertEqual(self.run_cmd(*args)[0], 0)
        self.assertEqual(self.run_cmd(*args)[0], 0)
        files = sorted(p.name for p in (repo / "docs/estimation/actuals").iterdir())
        self.assertEqual(files, ["2026-02-12-reschedule-cancel-2.yaml", "2026-02-12-reschedule-cancel.yaml"])
        entry = yaml.safe_load((repo / "docs/estimation/actuals" / files[1]).read_text())
        self.assertEqual(entry, {"date": "2026-02-12", "phase": "phase-2", "hours": 100.0, "work": "Reschedule & cancel"})

    def test_shows_the_phase_and_warns_over_the_limit(self):
        repo = self.repo("api", actuals=[("phase-2", 245)])
        code, out, _ = self.run_cmd("log", "--dir", str(repo), "--phase", "phase-2", "--hours", "100", "--work", "x")
        self.assertEqual(code, 0)
        self.assertIn("🔴 phase-2 Booking core: 345 h of 280 h, 23.2% over (the limit is 20%)", out)

    def test_refuses_bad_input_before_writing(self):
        repo = self.repo("api")
        for extra in (
            ["--phase", "phase-9", "--hours", "1"],
            ["--phase", "phase-1", "--hours", "0"],
            ["--phase", "phase-1", "--hours", "nan"],
            ["--phase", "phase-1", "--hours", "inf"],
            ["--phase", "phase-1", "--hours", "1", "--date", "today"],
            ["--phase", "phase-1", "--hours", "1", "--corrects", "no-such-entry.yaml"],
        ):
            with self.subTest(extra=extra):
                code, _, _ = self.run_cmd("log", "--dir", str(repo), "--work", "x", *extra)
                self.assertEqual(code, 1)
        self.assertEqual(list((repo / "docs/estimation/actuals").iterdir()), [])

    def test_a_correcting_entry_replaces_the_wrong_one_without_editing_it(self):
        repo = self.repo("api", actuals=[("phase-1", 1000)])
        wrong = repo / "docs/estimation/actuals/2026-02-01-work-0.yaml"
        before = wrong.read_text()
        code, out, _ = self.run_cmd(
            "log",
            "--dir",
            str(repo),
            "--phase",
            "phase-1",
            "--hours",
            "10",
            "--work",
            "work 0, corrected: 10 h, not 1000",
            "--corrects",
            wrong.name,
        )
        self.assertEqual(code, 0, out)
        self.assertEqual(wrong.read_text(), before)
        self.assertEqual(estimate.tally(repo)["phases"][0]["used"], 10)

    def test_a_correction_keeps_the_plan_logged(self):
        repo = self.repo("api")
        plans = repo / "docs/superpowers/plans"
        plans.mkdir(parents=True)
        (plans / "a.md").write_text("Estimate: 20 h (phase phase-2)\n")
        plan = "docs/superpowers/plans/a.md"
        self.run_cmd(
            "log", "--dir", str(repo), "--phase", "phase-2", "--hours", "100", "--work", "a", "--plan", plan, "--date", "2026-02-12"
        )
        self.run_cmd(
            "log", "--dir", str(repo), "--phase", "phase-2", "--hours", "10", "--work", "a, corrected", "--corrects", "2026-02-12-a.yaml"
        )
        _, out, _ = self.run_cmd("plan-check", "--dir", str(repo), "--phase", "phase-2", "--hours", "5")
        self.assertIn("270 h left (10 h of 280 h used)", out)
        self.assertNotIn("planned and not logged", out)


class RoadmapTest(Base):
    def test_table_copies_the_numbers(self):
        repo = self.repo("api")
        code, out, _ = self.run_cmd("roadmap", "--dir", str(repo))
        self.assertEqual(code, 0)
        self.assertIn("| phase-2 Booking core | Slots, Booking | 280 | Week 7: demo |", out)
        self.assertIn("Total: 440 h. Delivery: Week 7.", out)


if __name__ == "__main__":
    unittest.main()
