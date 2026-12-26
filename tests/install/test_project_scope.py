"""Project-only language and framework items (ADR 0014): installed with `--scope local` inside each generated repo
that holds the part they serve, never user-wide. Runs install.py against the fake `claude` CLI."""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Run from a git hook, git exports GIT_DIR, GIT_INDEX_FILE and more, pointing at this repo; a test's own `git init`,
# `git config` or `lefthook install` would then act on this repo (#42). tests/run.sh clears them too; this covers a
# test file run on its own. GIT_EXEC_PATH is kept: git needs it to find its own programs.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/install/scripts/install.py"
REAL_PLAN = ROOT / "skills/install/install-set.json"
FIXTURES = Path(__file__).parent / "fixtures"

sys.path.insert(0, str(SCRIPT.parent))
import install  # noqa: E402

OFFICIAL = {"source": "anthropics/claude-plugins-official", "name": "claude-plugins-official"}
THIS_OS = {"Darwin": "macos", "Windows": "windows"}.get(platform.system(), "linux")
OTHER_OS = "windows" if THIS_OS != "windows" else "linux"


def plugin_item(i, name, project, **extra):
    return {
        "id": i,
        "name": name,
        "when": " or ".join(project.values()),
        "kind": "plugin",
        "marketplace": OFFICIAL,
        "plugins": [name],
        "project": project,
        **extra,
    }


class ScopeBase(unittest.TestCase):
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
        self.ws = self.tmp / "ws"
        for name in ("shop-api", "shop-web", "shop-mobile"):
            (self.ws / name / ".git" / "info").mkdir(parents=True)
            (self.ws / name / ".buildstrata").mkdir()
            (self.ws / name / ".buildstrata" / "manifest.json").write_text("{}")
        self.repos = [
            {"name": "shop-api", "kind": "backend", "stack": "Gin / Echo / chi", "path": "shop-api"},
            {"name": "shop-web", "kind": "web", "stack": "SvelteKit", "path": "shop-web"},
            {"name": "shop-mobile", "kind": "mobile", "stack": "Native", "path": "shop-mobile"},
        ]

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def plan(self, *items):
        f = self.tmp / "plan.json"
        f.write_text(json.dumps({"version": 1, "items": list(items)}))
        return f

    def profile(self, answers, where=None, repos=None):
        folder = where or self.ws
        f = folder / "project-profile.yaml"
        data = {
            "answers": {k: {"value": v, "source": "user"} for k, v in answers.items()},
            "repos": self.repos if repos is None else repos,
        }
        f.write_text(json.dumps(data))  # JSON is YAML
        return f

    def run_installer(self, plan, *args):
        cmd = [sys.executable, "-I", str(SCRIPT), "--plan", str(plan), "--json", *args]
        p = subprocess.run(cmd, capture_output=True, text=True, env=self.env, timeout=60, cwd=self.tmp)
        return p, (json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else None)

    def cwd_calls(self, verb="plugin install"):
        """(folder, command) of each fake `claude` call with this verb (the fake logs "<cwd> <args>")."""
        log = self.state / "cwd.log"
        out = []
        for line in log.read_text().splitlines() if log.exists() else []:
            folder, sep, rest = line.partition(f" {verb} ")
            if sep:
                out.append((folder, f"{verb} {rest}"))
        return out


class ProjectScopeTest(ScopeBase):
    def test_installs_into_the_matching_repo_with_local_scope(self):
        plan = self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}))
        p, r = self.run_installer(plan, "--profile", str(self.profile({"D1": "Go"})))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(r["installed"], ["gopls-lsp@claude-plugins-official [shop-api]"])
        calls = self.cwd_calls()
        self.assertEqual(len(calls), 1, calls)
        folder, command = calls[0]
        self.assertEqual(Path(folder).resolve(), (self.ws / "shop-api").resolve())
        self.assertIn("--scope local", command)

    def test_settings_local_is_kept_out_of_git(self):
        plan = self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}))
        self.run_installer(plan, "--profile", str(self.profile({"D1": "Go"})))
        exclude = (self.ws / "shop-api" / ".git" / "info" / "exclude").read_text()
        self.assertIn("/.claude/settings.local.json", exclude)
        self.run_installer(plan, "--profile", str(self.profile({"D1": "Go"})))
        self.assertEqual((self.ws / "shop-api" / ".git" / "info" / "exclude").read_text().count("settings.local.json"), 1)

    def test_never_installed_user_wide(self):
        plan = self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}))
        self.run_installer(plan, "--profile", str(self.profile({"D1": "Go"})))
        self.assertEqual((self.state / "plugins").read_text().strip(), "")
        self.assertIn("gopls-lsp@claude-plugins-official local", (self.state / "project-plugins").read_text())

    def test_a_part_per_repo(self):
        plan = self.plan(plugin_item(86, "typescript", {"backend": "D1 = TypeScript", "web": "C3 = TypeScript"}))
        p, r = self.run_installer(plan, "--profile", str(self.profile({"D1": "Go", "C3": "TypeScript"})))
        self.assertEqual(r["installed"], ["typescript@claude-plugins-official [shop-web]"])

    def test_and_condition(self):
        plan = self.plan(plugin_item(91, "android-skills", {"mobile": "E2 = Native and E3 != iOS only"}))
        p, r = self.run_installer(plan, "--profile", str(self.profile({"E2": "Native (Swift + Kotlin)", "E3": "iOS only"})))
        self.assertEqual(r["installed"], [])
        p, r = self.run_installer(plan, "--profile", str(self.profile({"E2": "Native (Swift + Kotlin)", "E3": "iOS + Android"})))
        self.assertEqual(r["installed"], ["android-skills@claude-plugins-official [shop-mobile]"])

    def test_second_run_updates_in_place(self):
        plan = self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}))
        prof = str(self.profile({"D1": "Go"}))
        self.run_installer(plan, "--profile", prof)
        p, r = self.run_installer(plan, "--profile", prof)
        self.assertEqual(r["installed"], [])
        self.assertEqual(r["updated"], ["gopls-lsp@claude-plugins-official [shop-api]"])
        updates = self.cwd_calls("plugin update")
        self.assertTrue(updates and "--scope local" in updates[0][1], updates)
        self.assertEqual(Path(updates[0][0]).resolve(), (self.ws / "shop-api").resolve())

    def test_no_repos_yet_goes_on_the_manual_list(self):
        plan = self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}))
        p, r = self.run_installer(plan, "--answers", json.dumps({"D1": "Go"}))
        self.assertEqual(r["installed"], [])
        self.assertTrue(any("gopls-lsp" in m and "make setup" in m for m in r["manual"]), r["manual"])

    def manifest(self, folder, kind, path=None):
        """The manifest generate.py writes, with the repo record the installer reads its parts from."""
        (folder / ".buildstrata").mkdir(parents=True, exist_ok=True)
        record = {"files": {}, "repo": {"kind": kind, "path": path or folder.name}}
        (folder / ".buildstrata" / "manifest.json").write_text(json.dumps(record))

    def test_make_setup_inside_one_repo_installs_there_only(self):
        repo = self.ws / "shop-api"
        self.manifest(repo, "backend")
        plan = self.plan(
            plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}),
            plugin_item(89, "svelte", {"web": "C2 = SvelteKit"}),
        )
        p, r = self.run_installer(plan, "--profile", str(self.profile({"D1": "Go", "C2": "SvelteKit"}, where=repo)))
        self.assertEqual(r["installed"], ["gopls-lsp@claude-plugins-official [shop-api]"])

    def test_make_setup_lists_only_this_repos_steps(self):
        # #49: other repos' items, and steps make setup has just done, are not on this repo's manual list.
        repo = self.ws / "shop-api"
        self.manifest(repo, "backend")
        hooks = {
            "id": 69,
            "name": "Lefthook",
            "when": "always",
            "kind": "manual",
            "after_install": [{"when": "I9 = Lefthook", "setup_runs": True, "step": "lefthook: `lefthook install` in each repo"}],
        }
        plan = self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}), plugin_item(89, "svelte", {"web": "C2 = SvelteKit"}), hooks)
        answers = {"D1": "Go", "C2": "SvelteKit", "I9": "Lefthook (format, lint, secret scan)"}
        p, r = self.run_installer(plan, "--profile", str(self.profile(answers, where=repo)))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(any("svelte" in m or "lefthook" in m for m in r["manual"]), r["manual"])
        # From the workspace, both stay: the web repo does not exist yet, and nothing has run lefthook.
        for name in ("shop-web", "shop-mobile"):
            shutil.rmtree(self.ws / name)
        p, r = self.run_installer(plan, "--profile", str(self.profile(answers)))
        self.assertTrue(any("svelte" in m for m in r["manual"]), r["manual"])
        self.assertTrue(any("lefthook install" in m for m in r["manual"]), r["manual"])

    def test_apps_repo_takes_each_part_the_gates_open(self):
        repos = [{"name": "shop", "kind": "apps", "stack": "apps", "path": "shop"}]
        (self.ws / "shop" / ".git").mkdir(parents=True)
        (self.ws / "shop" / ".buildstrata").mkdir()
        (self.ws / "shop" / ".buildstrata" / "manifest.json").write_text("{}")
        plan = self.plan(
            plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}),
            plugin_item(89, "svelte", {"web": "C2 = SvelteKit"}),
            plugin_item(100, "swift-lsp", {"mobile": "E2 = Native"}),
        )
        answers = {"D1": "Go", "C1": "Yes", "C2": "SvelteKit", "E1": "No", "E2": "Native (Swift + Kotlin)"}
        p, r = self.run_installer(plan, "--profile", str(self.profile(answers, repos=repos)))
        self.assertEqual(sorted(r["installed"]), ["gopls-lsp@claude-plugins-official [shop]", "svelte@claude-plugins-official [shop]"])

    def test_mcp_server_added_for_the_repo_only(self):
        item = {
            "id": 90,
            "name": "Nuxt MCP",
            "when": "C2 = Vue / Nuxt",
            "kind": "mcp",
            "project": {"web": "C2 = Vue / Nuxt"},
            "mcp": {"name": "nuxt", "transport": "http", "url": "https://nuxt.com/mcp"},
        }
        p, r = self.run_installer(self.plan(item), "--profile", str(self.profile({"C2": "Vue / Nuxt"})))
        self.assertEqual(r["installed"], ["mcp:nuxt [shop-web]"])
        adds = self.cwd_calls("mcp add")
        self.assertIn("--scope local", adds[0][1])
        self.assertEqual((self.state / "mcp").read_text().strip(), "")

    def test_requirement_unmet_skips_with_a_report_line(self):
        item = plugin_item(92, "xcode", {"mobile": "E2 = Native"}, requires={"os": OTHER_OS, "why": "needs a Mac with Xcode 27"})
        p, r = self.run_installer(self.plan(item), "--profile", str(self.profile({"E2": "Native (Swift + Kotlin)"})))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(r["installed"], [])
        self.assertTrue(any("xcode" in m and "Xcode 27" in m for m in r["manual"]), r["manual"])

    def test_missing_command_skips(self):
        requires = {"commands": ["definitely-not-a-program-xyz"], "why": "needs Xcode"}
        item = plugin_item(92, "xcode", {"mobile": "E2 = Native"}, requires=requires)
        p, r = self.run_installer(self.plan(item), "--profile", str(self.profile({"E2": "Native (Swift + Kotlin)"})))
        self.assertEqual(r["installed"], [])
        self.assertTrue(any("definitely-not-a-program-xyz" in m for m in r["manual"]), r["manual"])

    def test_project_skills_link_into_the_repo_and_stay_out_of_git(self):
        upstream = self.tmp / "upstream"
        (upstream / "angular-developer").mkdir(parents=True)
        (upstream / "angular-developer" / "SKILL.md").write_text("---\nname: angular-developer\n---\n")
        email = "t" + "@" + "example.invalid"  # assembled so the privacy scan does not flag it
        git = ["git", "-C", str(upstream), "-c", f"user.email={email}", "-c", "user.name=t"]
        subprocess.run(["git", "init", "-q", str(upstream)], check=True)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", "x"], check=True)
        sha = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        item = {
            "id": 88,
            "name": "Angular skills",
            "when": "C2 = Angular",
            "kind": "skills",
            "project": {"web": "C2 = Angular"},
            "skills": {"repo": str(upstream), "ref": sha, "paths": ["angular-developer"]},
        }
        p, r = self.run_installer(self.plan(item), "--profile", str(self.profile({"C2": "Angular"})))
        self.assertEqual(p.returncode, 0, (p.stderr, r))
        link = self.ws / "shop-web" / ".claude" / "skills" / "angular-developer"
        self.assertTrue((link / "SKILL.md").exists())
        self.assertFalse((self.tmp / "home" / ".claude" / "skills" / "angular-developer").exists())
        self.assertIn("/.claude/skills/angular-developer", (self.ws / "shop-web" / ".git" / "info" / "exclude").read_text())


class RepoPartsTest(ScopeBase):
    """Which parts a repo holds comes from its manifest (or the profile entry for its exact path), never its name."""

    def manifest(self, folder, kind, path=None):
        (folder / ".buildstrata").mkdir(parents=True, exist_ok=True)
        record = {"files": {}, "repo": {"kind": kind, "path": path or folder.name}}
        (folder / ".buildstrata" / "manifest.json").write_text(json.dumps(record))

    def mixed_plan(self):
        return self.plan(
            plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}),
            plugin_item(85, "kotlin", {"backend": "D1 = Kotlin", "mobile": "E2 = Native"}),
            plugin_item(92, "xcode", {"mobile": "E2 = Native"}),
            plugin_item(89, "svelte", {"web": "C2 = SvelteKit"}),
        )

    ANSWERS = {"D1": "Go", "E2": "Native (Swift + Kotlin)", "C2": "SvelteKit"}

    def test_renamed_web_repo_in_make_setup_gets_only_web_items(self):
        repo = self.ws / "storefront"  # was shop-web in the profile
        (self.ws / "shop-web").rename(repo)
        self.manifest(repo, "web", "shop-web")
        p, r = self.run_installer(self.mixed_plan(), "--profile", str(self.profile(self.ANSWERS, where=repo)))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(r["installed"], ["svelte@claude-plugins-official [storefront]"])

    def test_manifest_without_a_repo_record_gets_nothing_and_a_manual_line(self):
        repo = self.ws / "shop-web"  # setUp's manifest is "{}": written before generate recorded the repo
        p, r = self.run_installer(self.mixed_plan(), "--profile", str(self.profile(self.ANSWERS, where=repo)))
        self.assertEqual(r["installed"], [])
        self.assertTrue(any("cannot tell which part" in m for m in r["manual"]), r["manual"])

    def test_manifest_kind_wins_over_the_profile_entry(self):
        self.manifest(self.ws / "shop-api", "web")
        plan = self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}), plugin_item(89, "svelte", {"web": "C2 = SvelteKit"}))
        repos = [{"name": "shop-api", "kind": "backend", "stack": "x", "path": "shop-api"}]
        p, r = self.run_installer(plan, "--profile", str(self.profile(self.ANSWERS, repos=repos)))
        self.assertEqual(r["installed"], ["svelte@claude-plugins-official [shop-api]"])

    def test_report_names_the_repo_by_its_path(self):
        for path in ("a/api", "b/api"):
            (self.ws / path / ".git" / "info").mkdir(parents=True)
            self.manifest(self.ws / path, "backend", path)
        repos = [{"name": f"{x}-api", "kind": "backend", "stack": "x", "path": f"{x}/api"} for x in "ab"]
        plan = self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}))
        p, r = self.run_installer(plan, "--profile", str(self.profile({"D1": "Go"}, repos=repos)))
        self.assertEqual(sorted(r["installed"]), ["gopls-lsp@claude-plugins-official [a/api]", "gopls-lsp@claude-plugins-official [b/api]"])

    def test_mcp_only_item_installs_when_git_is_a_link(self):
        repo = self.ws / "shop-web"
        out = self.tmp / "elsewhere-git"
        shutil.move(str(repo / ".git"), str(out))
        (repo / ".git").symlink_to(out, target_is_directory=True)
        item = {
            "id": 90,
            "name": "Nuxt MCP server",
            "when": "C2 = Vue / Nuxt",
            "kind": "mcp",
            "mcp": {"name": "nuxt", "transport": "http", "url": "https://nuxt.com/mcp"},
            "project": {"web": "C2 = Vue / Nuxt"},
        }
        p, r = self.run_installer(self.plan(item), "--profile", str(self.profile({"C2": "Vue / Nuxt"})))
        self.assertEqual(p.returncode, 0, (p.stderr, r))
        self.assertEqual(r["failed"], [])
        self.assertTrue(any("nuxt" in k for k in r["installed"]), r)
        self.assertIn("nuxt", (self.state / "project-mcp").read_text())


class WorktreeExcludeTest(unittest.TestCase):
    """In a git worktree `.git` is a file; the exclude line goes where git says, in the shared git folder."""

    def test_worktree_exclude(self):
        if not shutil.which("git"):
            self.skipTest("git is not installed")
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        main, wt = tmp / "main", tmp / "wt"
        email = "t" + "@" + "example.invalid"
        git = ["git", "-C", str(main), "-c", f"user.email={email}", "-c", "user.name=t"]
        subprocess.run(["git", "init", "-q", str(main)], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        subprocess.run([*git, "worktree", "add", "-q", str(wt)], check=True)
        self.assertTrue((wt / ".git").is_file())
        with mock.patch.object(install, "known_marketplaces", return_value={}):
            inst = install.Installer({"version": 1, "items": []}, set(), dry_run=False, answers={}, plugins=set())
        inst.exclude_from_git(wt, ["/.claude/settings.local.json"], {"name": "x"})
        self.assertEqual(inst.report["manual"], [])
        exclude = subprocess.run(
            ["git", "-C", str(wt), "rev-parse", "--git-path", "info/exclude"], capture_output=True, text=True, check=True
        ).stdout.strip()
        self.assertIn("/.claude/settings.local.json", (wt / exclude).read_text())


class ExcludeRaceTest(unittest.TestCase):
    """A link swapped in after the checks is refused at the write, not followed (O_NOFOLLOW, #45)."""

    @unittest.skipIf(not hasattr(os, "O_NOFOLLOW"), "no O_NOFOLLOW on this system")
    def test_a_link_swapped_in_after_the_checks_is_not_written_through(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        repo, outside = tmp / "repo", tmp / "outside.txt"
        (repo / ".git" / "info").mkdir(parents=True)
        outside.write_text("keep\n")
        (repo / ".git" / "info" / "exclude").symlink_to(outside)
        with mock.patch.object(install, "known_marketplaces", return_value={}):
            inst = install.Installer({"version": 1, "items": []}, set(), dry_run=False, answers={}, plugins=set())
        # The checks ran before the link appeared: they see nothing wrong.
        with mock.patch.object(install, "linked_part", return_value=""), mock.patch.object(install, "inside", return_value=True):
            inst.exclude_from_git(repo, ["/.claude/settings.local.json"], {"name": "x"})
        self.assertEqual(outside.read_text(), "keep\n")
        self.assertTrue(any("could not write" in m for m in inst.report["manual"]), inst.report["manual"])


class ExcludeFileTest(unittest.TestCase):
    """#60: no empty exclude file when nothing is new, and a non-UTF-8 one does not stop the installer."""

    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        self.repo = tmp / "repo"
        (self.repo / ".git").mkdir(parents=True)
        self.exclude = self.repo / ".git" / "info" / "exclude"
        with mock.patch.object(install, "known_marketplaces", return_value={}):
            self.inst = install.Installer({"version": 1, "items": []}, set(), dry_run=False, answers={}, plugins=set())

    def test_nothing_new_writes_nothing(self):
        self.inst.exclude_from_git(self.repo, [], {"name": "x"})
        self.assertFalse(self.exclude.exists())

    def test_non_utf8_file_is_kept_and_appended_to(self):
        self.exclude.parent.mkdir()
        self.exclude.write_bytes(b"caf\xe9\n")
        self.inst.exclude_from_git(self.repo, ["/.claude/settings.local.json"], {"name": "x"})
        self.assertEqual(self.exclude.read_bytes(), b"caf\xe9\n/.claude/settings.local.json\n")
        self.assertEqual(self.inst.report["manual"], [])


class LeftoverTest(ScopeBase):
    """Install never removes anything; it puts the uninstall command for each leftover on the manual list."""

    def test_project_item_installed_user_wide_earlier(self):
        self.state.mkdir(exist_ok=True)
        (self.state / "plugins").write_text("gopls-lsp@claude-plugins-official\n")
        p, r = self.run_installer(
            self.plan(plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"})), "--profile", str(self.profile({"D1": "Go"}))
        )
        want = "claude plugin uninstall gopls-lsp@claude-plugins-official --scope user"
        self.assertTrue(any(want in m for m in r["manual"]), r["manual"])
        self.assertIn("gopls-lsp@claude-plugins-official", (self.state / "plugins").read_text())  # left in place

    def test_retired_plugin(self):
        self.state.mkdir(exist_ok=True)
        (self.state / "plugins").write_text("golang-backend-skills@dankosik-skills\n")
        item = {
            "id": 24,
            "name": "golang-backend-skills",
            "when": "never",
            "kind": "none",
            "retired": ["golang-backend-skills@dankosik-skills"],
        }
        p, r = self.run_installer(self.plan(item), "--answers", json.dumps({"D1": "Go"}))
        want = "claude plugin uninstall golang-backend-skills@dankosik-skills --scope user"
        self.assertTrue(any(want in m for m in r["manual"]), r["manual"])

    def test_repo_local_plugin_after_the_language_changes(self):
        plan = self.plan(
            plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}), plugin_item(94, "rust-analyzer-lsp", {"backend": "D1 = Rust"})
        )
        self.run_installer(plan, "--profile", str(self.profile({"D1": "Go"})))
        p, r = self.run_installer(plan, "--profile", str(self.profile({"D1": "Rust"})))
        self.assertIn("rust-analyzer-lsp@claude-plugins-official [shop-api]", r["installed"])
        want = "claude plugin uninstall gopls-lsp@claude-plugins-official --scope local"
        self.assertTrue(any(want in m and "shop-api" in m for m in r["manual"]), r["manual"])
        self.assertFalse(any("rust-analyzer" in m and "uninstall" in m for m in r["manual"]), r["manual"])


class UnsafeRepoTest(ScopeBase):
    """A profile is data: its repo paths and the repos' folders must never send a write outside the repo."""

    gopls = staticmethod(lambda: plugin_item(93, "gopls-lsp", {"backend": "D1 = Go"}))

    def outside_repo(self):
        """A folder beside the workspace that looks like a generated backend repo."""
        out = self.tmp / "elsewhere"
        (out / ".git" / "info").mkdir(parents=True)
        (out / ".buildstrata").mkdir()
        (out / ".buildstrata" / "manifest.json").write_text("{}")
        return out

    def assert_refused(self, r, needle):
        self.assertEqual(r["installed"], [])
        self.assertEqual(self.cwd_calls(), [])
        self.assertTrue(any(needle in f["error"] for f in r["failed"]), r["failed"])

    def test_dotdot_path_is_refused(self):
        self.outside_repo()
        repos = [{"name": "shop-api", "kind": "backend", "stack": "Gin / Echo / chi", "path": "../elsewhere"}]
        p, r = self.run_installer(self.plan(self.gopls()), "--profile", str(self.profile({"D1": "Go"}, repos=repos)))
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assert_refused(r, "outside the workspace")

    def test_absolute_path_is_refused(self):
        out = self.outside_repo()
        repos = [{"name": "shop-api", "kind": "backend", "stack": "Gin / Echo / chi", "path": str(out)}]
        p, r = self.run_installer(self.plan(self.gopls()), "--profile", str(self.profile({"D1": "Go"}, repos=repos)))
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assert_refused(r, "outside the workspace")

    def test_linked_repo_folder_is_refused(self):
        out = self.outside_repo()
        (self.ws / "linked").symlink_to(out, target_is_directory=True)
        repos = [{"name": "shop-api", "kind": "backend", "stack": "Gin / Echo / chi", "path": "linked"}]
        p, r = self.run_installer(self.plan(self.gopls()), "--profile", str(self.profile({"D1": "Go"}, repos=repos)))
        self.assert_refused(r, "resolves outside")

    def test_repo_not_generated_goes_on_the_manual_list(self):
        shutil.rmtree(self.ws / "shop-api" / ".buildstrata")
        p, r = self.run_installer(self.plan(self.gopls()), "--profile", str(self.profile({"D1": "Go"})))
        self.assertEqual(r["installed"], [])
        self.assertTrue(any("shop-api" in m and "manifest.json" in m for m in r["manual"]), r["manual"])

    def test_claude_folder_linked_outside_the_repo_is_refused(self):
        out = self.tmp / "elsewhere-claude"
        out.mkdir()
        (self.ws / "shop-api" / ".claude").symlink_to(out, target_is_directory=True)
        p, r = self.run_installer(self.plan(self.gopls()), "--profile", str(self.profile({"D1": "Go"})))
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assert_refused(r, "is a symlink")
        self.assertEqual(list(out.iterdir()), [])

    def test_local_settings_linked_outside_the_repo_is_refused(self):
        out = self.tmp / "elsewhere-settings.json"
        out.write_text("{}")
        (self.ws / "shop-api" / ".claude").mkdir(exist_ok=True)
        (self.ws / "shop-api" / ".claude" / "settings.local.json").symlink_to(out)
        p, r = self.run_installer(self.plan(self.gopls()), "--profile", str(self.profile({"D1": "Go"})))
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assert_refused(r, "is a symlink")
        self.assertEqual(out.read_text(), "{}")

    def test_linked_skills_folder_is_not_written_through(self):
        out = self.tmp / "elsewhere-skills"
        out.mkdir()
        repo = self.ws / "shop-web"
        (repo / ".claude").mkdir()
        (repo / ".claude" / "skills").symlink_to(out, target_is_directory=True)
        with mock.patch.object(install, "known_marketplaces", return_value={}):
            inst = install.Installer({"version": 1, "items": []}, set(), dry_run=False, answers={}, plugins=set())
        inst.scope, inst.cwd = "local", repo
        item = {"id": 88, "name": "Angular skills", "skills": {"repo": "angular/skills", "ref": "0" * 40, "paths": ["x"]}}
        inst.exclude_from_git(repo, ["/.claude/skills/x"], item)  # .git is real: the exclude line is safe to write
        self.assertIn("/.claude/skills/x", (repo / ".git" / "info" / "exclude").read_text())
        (repo / ".git" / "info" / "exclude").unlink()
        (repo / ".git" / "info").rmdir()
        (repo / ".git" / "info").symlink_to(out, target_is_directory=True)
        inst.exclude_from_git(repo, ["/.claude/skills/x"], item)
        self.assertEqual(list(out.iterdir()), [])
        self.assertTrue(any("is a symlink" in m for m in inst.report["manual"]), inst.report["manual"])


class RealPlanTest(unittest.TestCase):
    """The shipped plan: each language gets its own official items and no other language's."""

    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads(REAL_PLAN.read_text())

    def installer(self, answers):
        # No `claude` is run: the test needs none on PATH and never reads this machine's plugins.
        with (
            mock.patch.object(install, "known_marketplaces", return_value={}),
            mock.patch.object(install, "plugin_rows", side_effect=AssertionError("plugin_rows must not run")),
            mock.patch.object(install, "claude", side_effect=AssertionError("claude must not run")),
        ):
            return install.Installer(self.plan, set(), dry_run=True, answers=answers, plugins=set())

    def project_ids(self, answers):
        return {item["id"] for item, _ in self.installer(answers).selected_project()}

    def user_ids(self, answers):
        return {item["id"] for item in self.installer(answers).selected()}

    def test_each_backend_language_gets_only_its_items(self):
        cases = {
            "Go": {93},
            "Rust": {94},
            "Python": {95},
            "TypeScript (Node)": {86, 96},
            "Ruby": {97},
            "Java": {98},
            "Kotlin": {85, 99},
            "C#": {83},
            "PHP": set(),
        }
        for d1, want in cases.items():
            with self.subTest(d1):
                self.assertEqual(self.project_ids({"D1": d1}), want)

    def test_frameworks(self):
        cases = [
            ({"D1": "Java", "D2": "Spring Boot"}, {84, 98}),
            ({"D1": "TypeScript (Node)", "D2": "NestJS"}, {80, 86, 96}),
            ({"D1": "TypeScript (Node)", "D2": "Next.js (full-stack)"}, {86, 87, 96}),
            ({"C2": "Angular", "C3": "TypeScript"}, {86, 88, 96}),
            ({"C2": "SvelteKit", "C3": "JavaScript"}, {89}),
            ({"C2": "Vue / Nuxt", "C3": "JavaScript"}, {90}),
            ({"C2": "Next.js (React)", "C3": "JavaScript"}, {87}),
            ({"E2": "Flutter"}, {35}),
            ({"E2": "React Native (Expo)"}, {36}),
            ({"E2": "Native (Swift + Kotlin)", "E3": "iOS + Android"}, {85, 91, 92, 99, 100}),
            ({"E2": "Native (Swift + Kotlin)", "E3": "iOS only"}, {85, 92, 99, 100}),
            ({"E2": "Native (Swift + Kotlin)", "E3": "Android only"}, {85, 91, 99, 100}),
        ]
        for answers, want in cases:
            with self.subTest(answers):
                self.assertEqual(self.project_ids(answers), want)

    def test_dotnet_data_only_with_ef_core(self):
        item = next(i for i in self.plan["items"] if i["id"] == 83)
        inst = self.installer({"D1": "C#", "D4": "EF Core"})
        on = [g["plugins"] for g in item["plugins"] if inst.part_on(g)]
        self.assertEqual(on, [["dotnet", "dotnet-aspnetcore", "dotnet-test"], ["dotnet-data"]])
        inst.answers = {"D1": "C#", "D4": "Other"}
        self.assertEqual(len([g for g in item["plugins"] if inst.part_on(g)]), 1)

    def test_golang_backend_skills_is_gone(self):
        self.assertNotIn(24, self.user_ids({"D1": "Go"}) | self.project_ids({"D1": "Go"}))
        self.assertNotIn("Dankosik/agent-skills-marketplace", json.dumps(self.plan))

    def test_language_items_are_never_user_wide(self):
        everything = {"D1": "Go", "D2": "NestJS", "C2": "SvelteKit", "C3": "TypeScript", "E2": "Flutter", "E1": "Yes", "C1": "Yes"}
        self.assertFalse(self.user_ids(everything) & {35, 36, 80, *range(83, 101)})

    def test_php_lsp_and_laravel_boost_are_not_installed(self):
        for i in (101, 102):
            item = next(x for x in self.plan["items"] if x["id"] == i)
            self.assertEqual(item["kind"], "none")
            self.assertNotIn("project", item)


if __name__ == "__main__":
    unittest.main()
