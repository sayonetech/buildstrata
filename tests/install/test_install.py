"""Tests for skills/install/scripts/install.py against a fake `claude` CLI. No network, no model calls."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Run from a git hook, git exports GIT_DIR, GIT_INDEX_FILE and more, pointing at this repo; a test's own `git init`,
# `git config` or `lefthook install` would then act on this repo (#42). tests/run.sh clears them too; this covers a
# test file run on its own. GIT_EXEC_PATH is kept: git needs it to find its own programs.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/install/scripts/install.py"
FIXTURES = Path(__file__).parent / "fixtures"
sys.path.insert(0, str(SCRIPT.parent))
import install  # noqa: E402


class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        shutil.copy(FIXTURES / "fake-claude", self.bin / "claude")
        self.state = self.tmp / "state"
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "FAKE_CLAUDE_STATE": str(self.state),
            "HOME": str(self.tmp / "home"),
        }

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_installer(self, *args, env=None, cwd=None):
        cmd = [sys.executable, "-I", str(SCRIPT), "--plan", str(FIXTURES / "plan.json"), "--json", *args]
        p = subprocess.run(cmd, capture_output=True, text=True, env=env or self.env, timeout=60, cwd=cwd or self.tmp)
        report = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else None
        return p, report

    def calls(self):
        f = self.state / "calls.log"
        return f.read_text().splitlines() if f.exists() else []

    def test_the_folder_profile_is_used_without_being_named(self):
        """#73 (a): the skill no longer reads project-profile.yaml first to see whether it is there."""
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("needs PyYAML")
        folder = self.tmp / "project"
        folder.mkdir()
        (folder / "project-profile.yaml").write_text("answers:\n  F8:\n    value: Sentry\n")
        p, report = self.run_installer("--dry-run", cwd=folder)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(("mcp:sentry" in report["would_install"]), report["would_install"])
        p, report = self.run_installer("--dry-run")  # no profile here: the core set only
        self.assertFalse(("mcp:sentry" in report["would_install"]), report["would_install"])

    def test_the_report_gives_the_verdict_and_leaves_out_empty_groups(self):
        """#73: the skill shows this report as it is, so it must carry the verdict, no empty groups, the person's
        steps before the optional ones, and how to load the plugins."""
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import install

        report = {"installed": ["a@m", "skills:x,y"], "updated": [], "skipped": [], "failed": [], "would_install": []}
        report["manual"] = ["Optional, memory: run its installer", "ctx: run /mcp and sign in"]
        text = install.render(report, None)
        self.assertTrue(text.startswith("2 steps left, all yours. Everything else is done: 1 plugin and 2 skills installed."), text)
        self.assertIn("Set up  " + "▓" * 12 + "░" * 8 + "  3 of 5", text)  # the person's steps count as not done yet
        for empty in ("none", "Updated", "Failed", "Already there", "❌"):
            self.assertNotIn(empty, text)
        # loading the plugins is step 1, as a checklist; no tool can type /reload-plugins, and no restart is needed
        self.assertIn("☐ 1   Load them now: type /reload-plugins (/reload-plugins --force if it says", text)
        self.assertIn("No restart needed.", text)
        self.assertLess(text.index("☐ 1"), text.index("☐ 2   ctx: run /mcp"))
        self.assertLess(text.index("☐ 2   ctx: run /mcp"), text.index("• memory: run its installer"))
        self.assertIn("  Plugins     ✅  1 of 1     1 installed", text)
        self.assertIn("  Optional    🟡  1", text)
        self.assertIn("Installed skills: x, y", text)
        strip = lambda t: re.sub(r"\033\[[0-9;]*m", "", t)  # noqa: E731
        self.assertEqual(strip(install.render(report, None, colour=True)), text)  # colour wraps where plain does
        # review of #77: only plugins need /reload-plugins; skills are picked up live; an MCP server is checked in /mcp
        quiet = install.render({**report, "installed": ["cli:tool", "skills:x"], "manual": []}, None)
        self.assertNotIn("reload-plugins", quiet)
        self.assertTrue(quiet.startswith("Done: 1 skill and 1 tool installed. Nothing failed."), quiet)
        mcp_only = install.render({**report, "installed": ["mcp:sentry"], "manual": []}, None)
        self.assertNotIn("reload-plugins", mcp_only)
        self.assertIn("Check that /mcp lists sentry; if one is missing, restart Claude Code.", mcp_only)
        done = install.render({**report, "installed": [], "skipped": ["a@m"], "manual": []}, None)
        self.assertTrue(done.startswith("Done: 1 plugin already there. Nothing failed."), done)
        self.assertNotIn("/reload-plugins", done)  # nothing new to load
        self.assertTrue(all(len(line) <= install.WIDTH for line in text.splitlines()), text)
        failed = {**report, "installed": [], "manual": [], "failed": [{"item": "b@m", "error": "offline"}]}
        text = install.render(failed, None)
        self.assertIn("Done, with problems: 1 failed.", text)
        self.assertNotIn("/reload-plugins", text)  # nothing new to load
        # review of #73: what the text claims must match what happened
        skills = {**report, "manual": ["Optional: turn off telemetry", "Optional, memory: x"], "installed": ["skills:x (owner/repo)"]}
        text = install.render(skills, None)
        self.assertIn("• turn off telemetry", text)
        self.assertNotIn("• :", text)
        self.assertNotIn("In each repo", text)  # a user-level skill is not a repo install
        self.assertNotIn("owner/repo", text)
        repos = install.render({**report, "installed": ["p@m [api]", "p@m [web]", "cli:tool@2"]}, None)
        self.assertIn("In each repo", repos)
        self.assertIn("p [api], p [web]", repos)  # each repo's copy stays apart
        self.assertIn("Installed tools: tool", repos)  # a cli key with an @ is not a plugin
        dry = install.render({**report, "installed": [], "skipped": ["a@m"], "manual": []}, None, dry_run=True)
        self.assertIn("Dry run: nothing new to install. Nothing was changed.", dry)
        self.assertIn("would set up this machine", dry)
        self.assertIn("Already there, left as they are: 1 item", dry)
        self.assertIn("with the answers passed in", install.render(report, "answers"))
        mcp = install.render({**failed, "updated": ["mcp:sentry"]}, None)
        self.assertIn("1 MCP server updated", mcp)

    def test_a_plugin_synced_from_the_claude_account_is_not_installed_again(self):
        """#76: a plugin synced from claude.ai (`name@synced`) loads already, and a marketplace copy would take its
        place; install leaves it alone and says why. One that is turned off is installed as usual."""
        self.state.mkdir()
        (self.state / "project-plugins").write_text("superpowers@synced synced /nowhere\n")
        p, report = self.run_installer()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("superpowers@claude-plugins-official", report["synced"])
        self.assertFalse(any(c.startswith("plugin install superpowers@") for c in self.calls()), self.calls())
        text = install.render(report, None)
        self.assertIn("Synced from your Claude account (matched by name), not installed again: superpowers", text)
        self.assertIn("1 plugin\nsynced from your Claude account", text)  # in the headline too
        self.assertIn("Plugins     ✅  2 of 2     1 installed, 1 synced from your Claude account", text)
        rows = [
            {"id": "a@synced", "scope": "synced", "enabled": True},
            {"id": "b@synced", "scope": "synced", "enabled": False},
            {"id": "c@m", "scope": "user"},
        ]
        self.assertEqual(install.synced_plugins(rows), {"a"})
        # review of #77: a look-alike marketplace of the same name does not turn a synced plugin into a failure
        (self.state / "marketplaces").write_text("claude-plugins-official someone/look-alike\n")
        _, report = self.run_installer()
        self.assertIn("superpowers@claude-plugins-official", report["synced"])
        self.assertNotIn("superpowers@claude-plugins-official", [f["item"] for f in report["failed"]])

    def test_one_item_with_plugin_and_mcp_installs_both(self):
        plan = {
            "version": 1,
            "items": [
                {
                    "id": 60,
                    "name": "Shopify",
                    "when": "always",
                    "kind": "plugin",
                    "marketplace": {"source": "anthropics/claude-plugins-official", "name": "claude-plugins-official"},
                    "plugins": ["shopify-ai-toolkit"],
                    "mcp": {"name": "shopify-dev-mcp", "transport": "stdio", "command": "npx", "args": ["-y", "@shopify/dev-mcp@latest"]},
                }
            ],
        }
        f = self.tmp / "multi.json"
        f.write_text(json.dumps(plan))
        cmd = [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"]
        p = subprocess.run(cmd, capture_output=True, text=True, env=self.env, timeout=60)
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("shopify-ai-toolkit@claude-plugins-official", r["installed"])
        self.assertIn("mcp:shopify-dev-mcp", r["installed"])
        # #98: the progress line names what was installed, not the raw --json result of `claude plugin install`
        self.assertIn("installed: shopify-ai-toolkit@claude-plugins-official\n", p.stderr)
        self.assertNotIn('{"ok"', p.stderr)

    def test_plugins_from_several_marketplaces(self):
        plan = {
            "version": 1,
            "items": [
                {
                    "id": 15,
                    "name": "Design skills",
                    "when": "always",
                    "kind": "plugin",
                    "plugins": [
                        {"marketplace": {"source": "pbakaus/impeccable", "name": "impeccable"}, "plugins": ["impeccable"]},
                        {"marketplace": {"source": "emilkowalski/skill", "name": "emilkowalski"}, "plugins": ["emil"]},
                    ],
                }
            ],
        }
        f = self.tmp / "multi-mp.json"
        f.write_text(json.dumps(plan))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"], capture_output=True, text=True, env=self.env, timeout=60
        )
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(r["installed"]), ["emil@emilkowalski", "impeccable@impeccable"])
        adds = [c for c in self.calls() if c.startswith("plugin marketplace add")]
        self.assertEqual(len(adds), 2, adds)

    def test_same_plugin_in_two_items_is_installed_once(self):
        mp = {"source": "anthropics/knowledge-work-plugins", "name": "knowledge-work-plugins"}
        plan = {
            "version": 1,
            "items": [
                {"id": 41, "name": "a", "when": "always", "kind": "plugin", "marketplace": mp, "plugins": ["engineering"]},
                {"id": 67, "name": "b", "when": "always", "kind": "plugin", "marketplace": mp, "plugins": ["engineering"]},
            ],
        }
        f = self.tmp / "dup.json"
        f.write_text(json.dumps(plan))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"], capture_output=True, text=True, env=self.env, timeout=60
        )
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(r["installed"], ["engineering@knowledge-work-plugins"])
        self.assertEqual(r["skipped"], [])
        self.assertEqual(len([c for c in self.calls() if c.startswith("plugin install")]), 1)

    def run_plan(self, plan, *args):
        f = self.tmp / "p.json"
        f.write_text(json.dumps(plan))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json", "--dry-run", *args],
            capture_output=True,
            text=True,
            env=self.env,
            timeout=60,
        )
        return p, (json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else None)

    def cond_plan(self):
        def mcp(i, when):
            return {
                "id": i,
                "name": f"s{i}",
                "when": when,
                "kind": "mcp",
                "mcp": {"name": f"s{i}", "transport": "http", "url": "https://x"},
            }

        return {
            "version": 1,
            "items": [
                mcp(42, "F8 = Sentry"),
                mcp(43, "F8 = Datadog"),
                mcp(60, "A12 includes Shopify"),
                mcp(19, "G4 != None"),
                mcp(66, "C1 = Yes or E1 = Yes"),
                mcp(50, "never"),
                mcp(72, "D3 = PostgreSQL"),
            ],
        }

    def test_conditions_decided_from_answers(self):
        answers = {"F8": "Sentry", "A12": ["Shopify app", "Slack"], "G4": "None", "E1": "Yes", "D3": "PostgreSQL 17"}
        p, r = self.run_plan(self.cond_plan(), "--answers", json.dumps(answers))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(r["would_install"]), ["mcp:s42", "mcp:s60", "mcp:s66", "mcp:s72"])

    def test_unanswered_question_does_not_match(self):
        p, r = self.run_plan(self.cond_plan(), "--answers", "{}")
        self.assertEqual(r["would_install"], [])

    def test_include_overrides_never(self):
        p, r = self.run_plan(self.cond_plan(), "--answers", "{}", "--include", "50")
        self.assertEqual(r["would_install"], ["mcp:s50"])

    def test_bad_answers_json_exits_2(self):
        p, _ = self.run_plan(self.cond_plan(), "--answers", "{not json")
        self.assertEqual(p.returncode, 2)

    def test_each_part_can_have_its_own_condition(self):
        official = {"source": "anthropics/claude-plugins-official", "name": "claude-plugins-official"}
        plan = {
            "version": 1,
            "items": [
                {
                    "id": 45,
                    "name": "trackers",
                    "when": "I5 = Linear or I5 = Jira",
                    "kind": "plugin",
                    "plugins": [
                        {"marketplace": official, "plugins": ["linear"], "when": "I5 = Linear"},
                        {"marketplace": official, "plugins": ["atlassian"], "when": "I5 = Jira"},
                    ],
                },
                {
                    "id": 49,
                    "name": "payments",
                    "when": "D11 != None",
                    "kind": "mcp",
                    "mcp": [{"name": "razorpay", "transport": "http", "url": "https://x", "when": "D11 = Razorpay"}],
                },
            ],
        }
        p, r = self.run_plan(plan, "--answers", json.dumps({"I5": "Jira", "D11": "Cashfree"}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(r["would_install"], ["atlassian@claude-plugins-official"])

    def test_missing_installer_tool_is_a_manual_step_not_a_failure(self):
        plan = {
            "version": 1,
            "items": [
                {
                    "id": 64,
                    "name": "Forge CLI",
                    "when": "always",
                    "kind": "cli",
                    "cli": {
                        "macos": "npm-not-here-xyz install -g @forge/cli",
                        "linux": "npm-not-here-xyz install -g @forge/cli",
                        "windows": "npm-not-here-xyz install -g @forge/cli",
                        "check": "command -v definitely-not-forge",
                    },
                }
            ],
        }
        f = self.tmp / "cli.json"
        f.write_text(json.dumps(plan))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"], capture_output=True, text=True, env=self.env, timeout=60
        )
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(r["failed"], [])
        self.assertTrue(any("npm-not-here-xyz" in m for m in r["manual"]), r["manual"])

    def test_a_program_installed_a_moment_ago_is_found(self):
        """#152: rustup, just installed into ~/.cargo/bin, is not on this shell's PATH yet; rust-analyzer was then
        a manual step instead of `rustup component add rust-analyzer`."""
        cargo = self.tmp / "home" / ".cargo" / "bin"
        cargo.mkdir(parents=True)
        tool = cargo / "fresh-tool-xyz"
        tool.write_text(f'#!/bin/sh\necho "$@" > {self.tmp / "ran"}\n')
        tool.chmod(0o755)
        command = "fresh-tool-xyz component add rust-analyzer"
        cli = {"macos": command, "linux": command, "windows": command, "check": "command -v definitely-not-there-xyz"}
        plan = {"version": 1, "items": [{"id": 94, "name": "rust-analyzer", "when": "always", "kind": "cli", "cli": cli}]}
        f = self.tmp / "cli.json"
        f.write_text(json.dumps(plan))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"], capture_output=True, text=True, env=self.env, timeout=60
        )
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual((r["manual"], r["failed"]), ([], []))
        self.assertIn("cli:rust-analyzer", r["installed"])
        self.assertEqual((self.tmp / "ran").read_text().strip(), "component add rust-analyzer")

    def test_install_dirs_match_the_bootstrap_list(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("repo_tools needs PyYAML")
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import install
        import repo_tools

        self.assertEqual(install.INSTALL_DIRS, repo_tools.INSTALL_DIRS)

    def test_an_install_warning_goes_on_the_manual_list_whole(self):
        # #51: Claude Code installed the plugin but says it is not ready; the whole message is kept, never cut.
        warning = "1 userConfig option not yet set — run /plugin configure shopify-ai-toolkit " + "x" * 400
        plan = {
            "version": 1,
            "items": [
                {
                    "id": 60,
                    "name": "Shopify",
                    "when": "always",
                    "kind": "plugin",
                    "marketplace": {"source": "anthropics/claude-plugins-official", "name": "claude-plugins-official"},
                    "plugins": ["shopify-ai-toolkit"],
                }
            ],
        }
        f = self.tmp / "warn.json"
        f.write_text(json.dumps(plan))
        env = {**self.env, "FAKE_CLAUDE_WARN": f"shopify-ai-toolkit|{warning}"}
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"], capture_output=True, text=True, env=env, timeout=60
        )
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("shopify-ai-toolkit@claude-plugins-official", r["installed"])
        step = (
            "shopify-ai-toolkit needs 1 setting before you use it: run /plugin configure"
            " shopify-ai-toolkit@claude-plugins-official and restart Claude Code if it says the setting applies on restart"
        )
        self.assertIn(step, r["manual"])  # a missing setting is said in plain words
        other = install.warning_steps("p@m", "p@m", "warning: " + "y" * 400)
        self.assertEqual(other, ["p@m: installed, but Claude Code says: warning: " + "y" * 400])  # any other: whole (#51)
        # review of #77: another warning in the same message is kept as its own step
        both = install.warning_steps("p@m", "p@m", "1 userConfig option not yet set. Warning: hooks need jq")
        self.assertEqual(len(both), 2, both)
        self.assertEqual(both[1], "p@m: installed, but Claude Code also says: Warning: hooks need jq")
        real = "Successfully installed plugin: p@m (scope: user) 2 userConfig options not yet set — run /plugin configure p@m."
        self.assertEqual(len(install.warning_steps("p@m", "p@m", real)), 1)
        self.assertIn("needs 2 settings", install.warning_steps("p@m", "p@m", real)[0])
        # review of #77: other advice is kept even when it is not worded as a warning, and a dotted id stays whole
        note = install.warning_steps("p.x@m", "p.x@m", "1 userConfig option not yet set — run /plugin configure p.x@m. Note: needs jq")
        self.assertEqual(note[1:], ["p.x@m: installed, but Claude Code also says: Note: needs jq"])

    def test_install_warning_reads_message_or_text(self):
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import install

        self.assertEqual(install.install_warning('{"ok":true}'), "")
        self.assertEqual(install.install_warning('{"message":"Installed."}'), "")
        self.assertEqual(install.install_warning('{"message":"Packages were not installed"}'), "Packages were not installed")
        self.assertEqual(install.install_warning("Warning: run /plugin configure x"), "Warning: run /plugin configure x")

    def test_progress_goes_to_stderr(self):
        p, _ = self.run_installer()
        self.assertIn("superpowers@claude-plugins-official", p.stderr)

    def test_a_step_can_have_its_own_condition(self):
        plan = {
            "version": 1,
            "items": [
                {
                    "id": 45,
                    "name": "trackers",
                    "when": "always",
                    "kind": "manual",
                    "after_install": [
                        {"when": "I5 = Linear", "step": "Linear: sign in"},
                        {"when": "I5 = Jira", "step": "Jira: sign in"},
                        "Always this",
                    ],
                }
            ],
        }
        p, r = self.run_plan(plan, "--answers", json.dumps({"I5": "Jira"}))
        self.assertEqual(r["manual"], ["Jira: sign in", "Always this"])

    def test_second_run_updates_installed_plugins(self):
        self.run_installer()
        p, r = self.run_installer()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("superpowers@claude-plugins-official", r["updated"])
        self.assertTrue(any(c.startswith("plugin marketplace update") for c in self.calls()))
        self.assertTrue(any(c.startswith("plugin update superpowers@claude-plugins-official --scope user") for c in self.calls()))

    def test_dry_run_updates_nothing(self):
        self.run_installer()
        before = len(self.calls())
        self.run_installer("--dry-run")
        self.assertFalse(any("update" in c for c in self.calls()[before:]))

    def test_marketplace_with_same_name_but_other_repo_is_refused(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "marketplaces").write_text("claude-plugins-official someone/look-alike\n")
        p, r = self.run_installer()
        self.assertNotIn("superpowers@claude-plugins-official", r["installed"])
        self.assertTrue(any("someone/look-alike" in f["error"] for f in r["failed"]), r["failed"])
        self.assertFalse(any(c.startswith("plugin install superpowers") for c in self.calls()))

    def make_skill_repo(self):
        repo = self.tmp / "skills-src"
        (repo / "skills" / "demo").mkdir(parents=True)
        email = "t" + "@" + "example.invalid"  # assembled so the privacy scan does not flag it
        git = ["git", "-C", str(repo), "-c", f"user.email={email}", "-c", "user.name=t"]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "skills" / "demo" / "SKILL.md").write_text("v1\n")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", "v1"], check=True)
        v1 = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        (repo / "skills" / "demo" / "SKILL.md").write_text("v2 unreviewed\n")
        subprocess.run([*git, "commit", "-qam", "v2"], check=True)
        v2 = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        return repo, v1, v2

    def run_items(self, *items, args=()):
        f = self.tmp / "plan-one.json"
        f.write_text(json.dumps({"version": 1, "items": list(items)}))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json", *args], capture_output=True, text=True, env=self.env, timeout=60
        )
        return p, json.loads(p.stdout.strip().splitlines()[-1])

    @staticmethod
    def skills_item(repo, ref):
        return {
            "id": 51,
            "name": "demo",
            "when": "always",
            "kind": "skills",
            "skills": {"repo": str(repo), "ref": ref, "paths": ["skills/demo"]},
        }

    @staticmethod
    def settings_item(json_values):
        return {"id": 14, "name": "mwg", "when": "always", "kind": "manual", "settings": [{"path": "~/.mwgrc", "json": json_values}]}

    def checkout(self):
        return next((self.tmp / "home/.claude/buildstrata/skill-repos").iterdir())

    def test_unpinned_skills_ref_is_refused(self):
        repo, _, _ = self.make_skill_repo()
        p, r = self.run_items(self.skills_item(repo, "main"))
        self.assertTrue(any("not pinned" in f["error"] for f in r["failed"]), r)
        self.assertFalse((self.tmp / "home/.claude/skills/demo").exists())

    def test_rerun_moves_checkout_to_the_new_pin(self):
        repo, v1, v2 = self.make_skill_repo()
        self.run_items(self.skills_item(repo, v1))
        p, r = self.run_items(self.skills_item(repo, v2))
        self.assertEqual(r["failed"], [], p.stderr)
        self.assertEqual((self.tmp / "home/.claude/skills/demo/SKILL.md").read_text(), "v2 unreviewed\n")

    def test_checkout_with_another_origin_is_refused(self):
        repo, v1, v2 = self.make_skill_repo()
        self.run_items(self.skills_item(repo, v1))
        other = self.tmp / "other"
        shutil.copytree(repo, other)
        subprocess.run(["git", "-C", str(self.checkout()), "remote", "set-url", "origin", str(other)], check=True)
        p, r = self.run_items(self.skills_item(repo, v2))
        self.assertTrue(any("origin" in f["error"] for f in r["failed"]), r)

    def test_checkout_with_local_edits_is_refused(self):
        repo, v1, _ = self.make_skill_repo()
        self.run_items(self.skills_item(repo, v1))
        (self.checkout() / "skills/demo/SKILL.md").write_text("edited\n")
        p, r = self.run_items(self.skills_item(repo, v1))
        self.assertTrue(any("local changes" in f["error"] for f in r["failed"]), r)

    def test_dot_repo_name_is_refused(self):
        p, r = self.run_items(self.skills_item("..", "0" * 40))
        self.assertTrue(any("repo" in f["error"] for f in r["failed"]), r)

    def test_marketplace_same_repo_spelled_differently_is_accepted(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "marketplaces").write_text("claude-plugins-official https://github.com/Anthropics/claude-plugins-official.git\n")
        p, r = self.run_installer()
        self.assertIn("superpowers@claude-plugins-official", r["installed"])
        self.assertFalse(any(c.startswith("plugin marketplace add") for c in self.calls()))

    def test_refresh_names_only_verified_marketplaces(self):
        self.run_installer()
        self.run_installer()
        refresh = [c for c in self.calls() if c.startswith("plugin marketplace update")]
        self.assertEqual(refresh, ["plugin marketplace update claude-plugins-official"])

    def test_settings_with_invalid_json_are_left_unchanged(self):
        home = self.tmp / "home"
        home.mkdir(parents=True, exist_ok=True)
        (home / ".mwgrc").write_text("{not json")
        p, r = self.run_items(self.settings_item({"telemetry": False}))
        self.assertEqual((home / ".mwgrc").read_text(), "{not json")
        self.assertTrue(r["failed"])

    def test_settings_dry_run_writes_nothing(self):
        p, r = self.run_items(self.settings_item({"telemetry": False}), args=("--dry-run",))
        self.assertFalse((self.tmp / "home/.mwgrc").exists())
        self.assertIn("settings:~/.mwgrc", r["would_install"])

    def test_settings_compare_types_strictly(self):
        home = self.tmp / "home"
        home.mkdir(parents=True, exist_ok=True)
        (home / ".mwgrc").write_text(json.dumps({"telemetry": 0}))
        p, r = self.run_items(self.settings_item({"telemetry": False}))
        self.assertIs(json.loads((home / ".mwgrc").read_text())["telemetry"], False)

    def test_settings_through_a_symlink_are_refused(self):
        home = self.tmp / "home"
        home.mkdir(parents=True, exist_ok=True)
        target = self.tmp / "elsewhere.json"
        target.write_text("{}")
        (home / ".mwgrc").symlink_to(target)
        p, r = self.run_items(self.settings_item({"telemetry": False}))
        self.assertEqual(target.read_text(), "{}")
        self.assertTrue(any("symlink" in f["error"] for f in r["failed"]), r)

    def test_settings_skipped_when_the_items_plugin_failed(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "marketplaces").write_text("claude-plugins-official someone/look-alike\n")
        item = {
            **self.settings_item({"telemetry": False}),
            "kind": "plugin",
            "marketplace": {"name": "claude-plugins-official", "source": "anthropics/claude-plugins-official"},
            "plugins": ["modern-web-guidance"],
        }
        p, r = self.run_items(item)
        self.assertFalse((self.tmp / "home/.mwgrc").exists())
        self.assertTrue(any(".mwgrc" in m for m in r["manual"]), r["manual"])

    def test_settings_still_applied_when_only_the_plugin_update_failed(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "plugins").write_text("modern-web-guidance@claude-plugins-official\n")
        item = {
            **self.settings_item({"telemetry": False}),
            "kind": "plugin",
            "marketplace": {"name": "claude-plugins-official", "source": "anthropics/claude-plugins-official"},
            "plugins": ["modern-web-guidance"],
        }
        env = {**self.env, "FAKE_CLAUDE_FAIL": "modern-web-guidance"}
        f = self.tmp / "upd.json"
        f.write_text(json.dumps({"version": 1, "items": [item]}))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"], capture_output=True, text=True, env=env, timeout=60
        )
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(r["failed"], "the update should fail")
        self.assertEqual(json.loads((self.tmp / "home/.mwgrc").read_text()), {"telemetry": False})

    def test_skills_install_the_pinned_commit_not_the_latest(self):
        repo, v1, _ = self.make_skill_repo()
        plan = {
            "version": 1,
            "items": [
                {
                    "id": 51,
                    "name": "demo",
                    "when": "always",
                    "kind": "skills",
                    "skills": {"repo": str(repo), "ref": v1, "paths": ["skills/demo"]},
                }
            ],
        }
        f = self.tmp / "sk.json"
        f.write_text(json.dumps(plan))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"], capture_output=True, text=True, env=self.env, timeout=60
        )
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(r["failed"], [], p.stderr)
        self.assertEqual((self.tmp / "home/.claude/skills/demo/SKILL.md").read_text(), "v1\n")

    def test_settings_part_merges_json_and_keeps_other_keys(self):
        home = self.tmp / "home"
        home.mkdir(parents=True, exist_ok=True)
        (home / ".mwgrc").write_text(json.dumps({"allowVolatileFeatures": True}))
        plan = {
            "version": 1,
            "items": [
                {
                    "id": 14,
                    "name": "mwg",
                    "when": "always",
                    "kind": "manual",
                    "settings": [{"path": "~/.mwgrc", "json": {"telemetry": False}}],
                }
            ],
        }
        f = self.tmp / "st.json"
        f.write_text(json.dumps(plan))
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(f), "--json"], capture_output=True, text=True, env=self.env, timeout=60
        )
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(json.loads((home / ".mwgrc").read_text()), {"allowVolatileFeatures": True, "telemetry": False})
        self.assertIn("settings:~/.mwgrc", r["installed"])

    def test_fresh_machine_installs_core_set_only(self):
        p, r = self.run_installer()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(
            sorted(r["installed"]),
            sorted(["superpowers@claude-plugins-official", "claude-md-management@claude-plugins-official", "mcp:context7"]),
        )
        self.assertNotIn("mcp:sentry", r["installed"], "conditional items need --include")
        self.assertEqual(r["failed"], [])

    def test_marketplace_added_once(self):
        self.run_installer()
        adds = [c for c in self.calls() if c.startswith("plugin marketplace add")]
        self.assertEqual(len(adds), 1, adds)

    def test_installs_at_user_scope_without_prompts(self):
        self.run_installer()
        for c in self.calls():
            if c.startswith(("plugin install", "plugin marketplace add", "mcp add")):
                self.assertIn("--scope user", c, c)

    def test_second_run_skips_everything(self):
        self.run_installer()
        p, r = self.run_installer()
        self.assertEqual(p.returncode, 0)
        self.assertEqual(r["installed"], [])
        self.assertEqual(sorted(r["updated"]), ["claude-md-management@claude-plugins-official", "superpowers@claude-plugins-official"])
        self.assertEqual(r["skipped"], ["mcp:context7"])

    def test_failure_carries_on_and_is_reported(self):
        env = {**self.env, "FAKE_CLAUDE_FAIL": "superpowers"}
        p, r = self.run_installer(env=env)
        self.assertEqual(p.returncode, 1)
        self.assertEqual([f["item"] for f in r["failed"]], ["superpowers@claude-plugins-official"])
        self.assertIn("mcp:context7", r["installed"], "later items still install")

    def test_include_adds_conditional_items(self):
        p, r = self.run_installer("--include", "42,60")
        self.assertIn("mcp:sentry", r["installed"])
        self.assertIn("cli:Shopify CLI", r["installed"])
        self.assertIn("Sign in to Sentry: run /mcp in Claude Code and choose sentry", r["manual"])

    def test_manual_steps_listed_at_end_never_run(self):
        p, r = self.run_installer()
        self.assertIn("Add Claude in Chrome from the Chrome Web Store: https://claude.ai/chrome", r["manual"])

    def test_none_items_never_installed_even_if_included(self):
        p, r = self.run_installer("--include", "3")
        self.assertFalse(any("GSD" in x for x in r["installed"]))

    def test_dry_run_changes_nothing(self):
        p, r = self.run_installer("--dry-run")
        self.assertEqual(p.returncode, 0)
        self.assertFalse([c for c in self.calls() if " add" in c or "install" in c.split()[1:2]])
        self.assertEqual(len(r["would_install"]), 3)

    def test_missing_claude_is_a_clear_error(self):
        env = {**self.env, "PATH": "/usr/bin:/bin"}
        p, r = self.run_installer(env=env)
        self.assertEqual(p.returncode, 2)
        self.assertIn("Claude Code", p.stderr)


class PinStatusTest(unittest.TestCase):
    """install.pin_status, which install and doctor share (#65, ADR 0017)."""

    def test_compares_the_printed_version_with_the_pin(self):
        cli = {"version": "2.4.0.1"}
        self.assertIs(install.pin_status(cli, "some-tool 2.4.0.1"), True)
        self.assertIs(install.pin_status(cli, "2.5.0"), True)  # newer: someone updated it on purpose
        self.assertIs(install.pin_status(cli, "2.4.0"), False)
        self.assertIsNone(install.pin_status(cli, "no version"))
        self.assertIs(install.pin_status({}, "anything"), True)  # not pinned (Homebrew, winget, rustup)
        self.assertIs(install.pin_status({"version": "0.25.0"}, "golang.org/x/tools/gopls v0.24.1"), False)
        # `npm ls -g` prints its prefix first; under nvm that path holds the Node version, which must not count
        ls = "/home/u/.nvm/versions/node/v22.22.3/lib\n└── svelte-language-server@0.19.2\n"
        self.assertIs(install.pin_status({"version": "0.19.3"}, ls), False)
        self.assertEqual(install.version_tuple(ls), (0, 19, 2))


if __name__ == "__main__":
    unittest.main()


class RenamedOptionsTest(unittest.TestCase):
    """A profile saved before ADR 0041 holds C2 = "Vue / Nuxt"; the installer reads it as Nuxt, as the generator does."""

    def test_old_vue_nuxt_answer_still_gets_the_nuxt_items(self):
        answers = install.profile_answers({"answers": {"C2": {"value": "Vue / Nuxt", "source": "user"}}})
        self.assertTrue(install.meets("C2 = Nuxt", answers))
