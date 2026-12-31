"""Tests for hooks/session-start: inject using-buildstrata only in a Buildstrata project (batch 2 design, decision 1)."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "hooks" / "session-start"
HOOKS_JSON = ROOT / "hooks" / "hooks.json"
SKILL = ROOT / "skills" / "using-buildstrata" / "SKILL.md"


def run(cwd, env_extra=None):
    env = {"PATH": os.environ.get("PATH", ""), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
    env.update(env_extra or {})
    return subprocess.run([shutil.which("bash") or "/bin/bash", str(HOOK)], cwd=cwd, capture_output=True, text=True, env=env, timeout=10)


class SessionStart(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def project(self, with_profile=True):
        repo = self.tmp / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "src" / "app").mkdir(parents=True)
        if with_profile:
            (repo / "project-profile.yaml").write_text("status: approved\nanswers: {}\n")
        return repo

    def test_silent_outside_a_buildstrata_project(self):
        r = run(self.project(with_profile=False))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "")

    def test_injects_the_skill_in_a_buildstrata_project(self):
        r = run(self.project())
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("buildstrata:using-buildstrata", ctx)
        body = SKILL.read_text().split("---", 2)[2].strip()
        self.assertIn(body[:200], ctx)

    def test_found_from_a_subfolder(self):
        r = run(self.project() / "src" / "app")
        self.assertIn("additionalContext", r.stdout)

    def test_a_profile_above_the_git_root_does_not_count(self):
        (self.tmp / "project-profile.yaml").write_text("status: approved\n")
        r = run(self.project(with_profile=False))
        self.assertEqual(r.stdout.strip(), "")

    def test_quotes_and_newlines_stay_valid_json(self):
        r = run(self.project())
        json.loads(r.stdout)  # raises if escaping broke

    def test_works_with_an_empty_path(self):
        r = run(self.project(), {"PATH": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("additionalContext", r.stdout)


class HooksJson(unittest.TestCase):
    def test_session_start_runs_the_hook(self):
        data = json.loads(HOOKS_JSON.read_text())
        entries = data["hooks"]["SessionStart"]
        commands = [h["command"] for e in entries for h in e["hooks"]]
        self.assertTrue(any("${CLAUDE_PLUGIN_ROOT}/hooks/session-start" in c for c in commands), commands)
        self.assertTrue(any(e.get("matcher") == "startup|clear|compact" for e in entries))

    def test_hook_is_executable(self):
        self.assertTrue(os.access(HOOK, os.X_OK))


class SkillSize(unittest.TestCase):
    def test_small_enough_to_inject_every_session(self):
        self.assertLess(len(SKILL.read_bytes()), 4096)


class ReviewFindings(unittest.TestCase):
    """skill-reviewer findings (2026-12-31)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_hooks_are_checked_out_with_lf(self):
        attrs = (ROOT / ".gitattributes").read_text()
        self.assertIn("hooks/** text eol=lf", attrs)
        for f in (ROOT / "hooks").iterdir():
            self.assertNotIn(b"\r", f.read_bytes(), f.name)

    def test_routing_order_follows_the_workflow(self):
        text = SKILL.read_text()
        order = [
            "buildstrata:research",
            "buildstrata:spec-template",
            "buildstrata:ui-spec",
            "buildstrata:api-contract",
            "buildstrata:plan-check",
            "buildstrata:estimate",
            "buildstrata:chrome-verify",
            "buildstrata:archive",
        ]
        positions = [text.index(name) for name in order]
        self.assertEqual(positions, sorted(positions))

    def test_escaping_of_quotes_backslashes_tabs_and_crlf(self):
        root = self.tmp / "plugin root"
        skill = root / "skills" / "using-buildstrata" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        body = 'say "hi" \\ path C:\\x\ttab\r\nnext line\n'
        skill.write_bytes(body.encode())
        repo = self.tmp / "repo"
        repo.mkdir()
        (repo / ".git").write_text("gitdir: /elsewhere\n")  # a worktree: .git is a file
        (repo / "project-profile.yaml").write_text("status: approved\n")
        out = json.loads(run(repo, {"CLAUDE_PLUGIN_ROOT": str(root)}).stdout)
        self.assertTrue(out["hookSpecificOutput"]["additionalContext"].endswith(body))

    def test_a_symlinked_working_folder_is_followed(self):
        repo = self.tmp / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "a" / "b").mkdir(parents=True)
        (repo / "project-profile.yaml").write_text("status: approved\n")
        link = self.tmp / "link"
        link.symlink_to(repo / "a" / "b")
        self.assertIn("additionalContext", run(link).stdout)

    def test_a_closed_stdout_exits_0(self):
        repo = self.tmp / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "project-profile.yaml").write_text("status: approved\n")
        env = {"PATH": os.environ.get("PATH", ""), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        r = subprocess.run(
            [shutil.which("bash") or "/bin/bash", "-c", f'"{HOOK}" >&-'], cwd=repo, env=env, capture_output=True, text=True, timeout=10
        )
        self.assertEqual(r.returncode, 0, r.stderr)


class PrReview(unittest.TestCase):
    """PR #181 review findings (2026-12-31)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_silent_while_the_profile_is_a_draft(self):
        repo = self.tmp / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "project-profile.yaml").write_text("# written by bootstrap\nstatus: draft\nanswers: {}\n")
        r = run(repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "")

    def test_skill_has_no_control_characters_the_hook_does_not_escape(self):
        text = SKILL.read_text()
        bad = sorted({hex(ord(c)) for c in text if ord(c) < 0x20 and c not in "\n\r\t"})
        self.assertEqual(bad, [], "the hook escapes only \\n, \\r and \\t")


if __name__ == "__main__":
    unittest.main()
